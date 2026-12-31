import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session

from app.identity_api import COOKIE_NAME, digest
from app.main import create_app
from app.models import LoginSession, User
from app.provision import provision_member
from app.settings import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run through the isolated Phase 2 PostgreSQL verifier.",
)

PASSWORD = "test-fixture-password-only"


@pytest.fixture
def identity():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    tag = uuid4().hex[:10]
    admin = f"admin-{tag}@example.test"
    executive = f"exec-{tag}@example.test"
    outsider = f"outside-{tag}@example.test"
    with Session(engine) as db:

        def provision(email, slug, name, role):
            return provision_member(
                db,
                email=email,
                full_name=email.split("@")[0],
                slug=f"{slug}-{tag}",
                workspace_name=name,
                role=role,
                password=PASSWORD,
            )

        operations = provision(admin, "a", "Operations", "administrator")
        research = provision(admin, "b", "Research", "executive")
        provision(executive, "a", "Operations", "executive")
        outside = provision(outsider, "c", "Outside", "administrator")
        db.commit()

    with TestClient(create_app(settings)) as client:
        client.headers["Origin"] = settings.frontend_origin
        yield client, engine, admin, executive, operations, research, outside
    engine.dispose()


def sign_in(client, email, password=PASSWORD, **kwargs):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, **kwargs)


def test_authentication_stores_hash_and_revokes_cookie(identity):
    client, engine, admin, *_ = identity
    assert client.get("/api/v1/dashboard").status_code == 401
    assert sign_in(client, admin, headers={"Origin": "http://localhost:45678"}).status_code == 403
    response = sign_in(client, admin.upper())
    assert response.status_code == 204
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=lax" in response.headers["set-cookie"].lower()
    token = client.cookies[COOKIE_NAME]
    with Session(engine) as db:
        assert db.get(LoginSession, digest(token)).expires_at > datetime.now(UTC)
        assert db.get(LoginSession, token) is None

    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set(COOKIE_NAME, token)
    assert client.get("/api/v1/dashboard").status_code == 401


def test_workspace_roles_policy_and_audit_stay_scoped(identity):
    client, _, admin, executive, operations, research, outside = identity
    assert sign_in(client, admin).status_code == 204
    response = client.get("/api/v1/dashboard")
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert report["active_workspace"]["id"] == str(operations)
    assert report["active_workspace"]["role"] == "administrator"
    assert report["member_count"] == 2
    assert {w["id"] for w in report["workspaces"]} == {str(operations), str(research)}
    assert (
        client.post(
            "/api/v1/workspace/policy", json={"meeting_visibility": "workspace"}
        ).status_code
        == 204
    )
    assert any(
        event["action"] == "policy_updated"
        for event in client.get("/api/v1/dashboard").json()["audit_events"]
    )
    assert (
        client.post("/api/v1/workspaces/switch", json={"workspace_id": str(outside)}).status_code
        == 403
    )
    assert (
        client.post("/api/v1/workspaces/switch", json={"workspace_id": str(research)}).status_code
        == 204
    )
    report = client.get("/api/v1/dashboard").json()
    assert report["active_workspace"]["role"] == "executive"
    assert report["meeting_visibility"] == "private"
    assert report["audit_events"] is None
    assert (
        client.post(
            "/api/v1/workspace/policy", json={"meeting_visibility": "workspace"}
        ).status_code
        == 403
    )

    assert sign_in(client, executive).status_code == 204
    assert client.get("/api/v1/dashboard").json()["audit_events"] is None
    assert (
        client.post("/api/v1/workspaces/switch", json={"workspace_id": str(research)}).status_code
        == 403
    )


def test_expiry_throttling_and_input_redaction(identity):
    client, engine, admin, *_ = identity
    wrong = sign_in(client, "nonexistent@example.test", "wrong")
    assert wrong.status_code == 401
    for _ in range(5):
        response = sign_in(client, admin, "wrong")
        assert response.status_code == 401 and response.json() == wrong.json()
    assert sign_in(client, admin).status_code == 401
    with engine.begin() as connection:
        connection.execute(
            update(User)
            .where(User.email == admin)
            .values(last_failed_at=datetime.now(UTC) - timedelta(minutes=16))
        )
    assert sign_in(client, admin).status_code == 204
    assert client.post("/api/v1/me/settings", json={"timezone": "Winterfell"}).status_code == 422
    assert client.post("/api/v1/me/settings", json={"timezone": "Europe/London"}).status_code == 204
    assert client.get("/api/v1/dashboard").json()["user"]["timezone"] == "Europe/London"

    invalid = sign_in(client, admin, "secret-stays-out-of-response" * 10)
    assert invalid.status_code == 422 and "secret-stays" not in invalid.text
    with engine.begin() as connection:
        connection.execute(
            update(LoginSession)
            .where(LoginSession.token_hash == digest(client.cookies[COOKIE_NAME]))
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert client.get("/api/v1/dashboard").status_code == 401
