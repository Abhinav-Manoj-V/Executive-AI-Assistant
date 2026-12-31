import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import AuditEvent, User, WorkspaceMembership
from app.provision import provision_member
from app.settings import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run through the isolated localhost PostgreSQL verifier.",
)

BASE = "/api/v1/assistant/conversations"
PASSWORD = "test-only-assistant-password"


@pytest.fixture
def assistant_data():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    tag = uuid4().hex[:10]
    admin = f"assistant-admin-{tag}@example.test"
    member = f"assistant-member-{tag}@example.test"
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

        workspace = provision(admin, "a-ops", "Operations", "administrator")
        provision(member, "a-ops", "Operations", "executive")
        research = provision(admin, "b-research", "Research", "administrator")
        db.commit()
    try:
        yield settings, engine, admin, member, workspace, research
    finally:
        engine.dispose()


def sign_in(client, settings, email):
    client.headers["Origin"] = settings.frontend_origin
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 204


def send(client, thread, text, request_id=None):
    return client.post(
        f"{BASE}/{thread}/messages",
        json={"content": text, "request_id": request_id or str(uuid4())},
    )


def test_history_survives_restart_and_is_owner_and_workspace_scoped(assistant_data):
    settings, _, admin, member, _, research = assistant_data
    request_id = str(uuid4())
    with TestClient(create_app(settings)) as client:
        assert client.get(BASE).status_code == 401
        sign_in(client, settings, admin)
        created = client.post(BASE)
        assert created.status_code == 201
        thread = created.json()["id"]
        response = send(client, thread, "Show workspace summary", request_id)
        assert response.status_code == 200
        messages = response.json()["messages"]
        assert [m["ordinal"] for m in messages] == [1, 2]
        assert "Membership count: 2" in messages[1]["content"]
        assert (
            send(client, thread, "Show workspace summary", request_id).json()["messages"]
            == messages
        )
        assert send(client, thread, "Different message", request_id).status_code == 409

    with TestClient(create_app(settings)) as client:
        sign_in(client, settings, admin)
        assert client.get(f"{BASE}/{thread}").json()["messages"] == messages
        assert (
            client.post(
                "/api/v1/workspaces/switch", json={"workspace_id": str(research)}
            ).status_code
            == 204
        )
        assert client.get(BASE).json() == []
        assert client.get(f"{BASE}/{thread}").status_code == 404

        sign_in(client, settings, member)
        assert client.get(f"{BASE}/{thread}").status_code == 404
        own = client.post(BASE).json()["id"]
        denial = send(client, own, "Set meeting privacy to workspace").json()
        assert not denial["approvals"] and "administrator" in denial["messages"][-1]["content"]


def test_exact_approval_edit_reject_and_concurrent_retry(assistant_data):
    settings, engine, admin, member, workspace, _ = assistant_data
    with TestClient(create_app(settings)) as owner, TestClient(create_app(settings)) as retry:
        sign_in(owner, settings, admin)
        sign_in(retry, settings, admin)
        thread = owner.post(BASE).json()["id"]
        path = f"{BASE}/{thread}/approvals/"
        missing = send(owner, thread, "Set meeting privacy").json()
        assert missing["messages"][-1]["kind"] == "clarification"
        proposal = send(owner, thread, "workspace").json()["approvals"][0]
        original = path + proposal["id"]
        assert proposal["status"] == "pending"
        assert owner.get("/api/v1/dashboard").json()["meeting_visibility"] == "private"

        with TestClient(create_app(settings)) as other:
            sign_in(other, settings, member)
            assert (
                other.post(original + "/decision", json={"decision": "approve"}).status_code == 404
            )

        revised = owner.post(original + "/edit", json={"meeting_visibility": "private"}).json()
        assert revised["supersedes_id"] == proposal["id"] and revised["status"] == "pending"
        assert owner.post(original + "/decision", json={"decision": "approve"}).status_code == 409
        assert (
            owner.post(path + revised["id"] + "/decision", json={"decision": "reject"}).json()[
                "status"
            ]
            == "rejected"
        )
        assert owner.get("/api/v1/dashboard").json()["meeting_visibility"] == "private"

        next_proposal = send(owner, thread, "Set meeting privacy to workspace").json()["approvals"][
            0
        ]
        decision = path + next_proposal["id"] + "/decision"
        with engine.begin() as connection:
            member_row = update(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace,
                WorkspaceMembership.user_id
                == select(User.id).where(User.email == admin).scalar_subquery(),
            )
            connection.execute(member_row.values(role="executive"))
        assert owner.post(decision, json={"decision": "approve"}).status_code == 403
        assert owner.get("/api/v1/dashboard").json()["meeting_visibility"] == "private"
        with engine.begin() as connection:
            connection.execute(member_row.values(role="administrator"))
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(client.post, decision, json={"decision": "approve"})
                for client in (owner, retry)
            ]
            results = [item.result() for item in requests]
        assert [r.status_code for r in results] == [200, 200]
        assert results[0].json() == results[1].json()
        assert (
            results[0].json()["result"] == "Default meeting privacy changed to workspace members."
        )
        assert owner.get("/api/v1/dashboard").json()["meeting_visibility"] == "workspace"

        with Session(engine) as db:
            events = db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.workspace_id == workspace, AuditEvent.action == "assistant_approved"
                )
            )
            assert events == 1
