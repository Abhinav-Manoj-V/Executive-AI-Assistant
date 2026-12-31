import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.identity_api import COOKIE_NAME, digest
from app.integration_models import GoogleIdentity, ProviderConnection
from app.main import create_app
from app.models import AuditEvent, LoginSession, User, Workspace, WorkspaceMembership
from app.passwords import verify_password
from app.settings import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run through the isolated PostgreSQL verifier.",
)

API = "/api/v1"
PASSWORD = " A lavender kite flies west "
NEXT_PASSWORD = " Cobalt lamps beside the window "


@pytest.fixture
def account_environment():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    try:
        yield settings, engine
    finally:
        engine.dispose()


def client_for(settings, transport=None):
    return TestClient(
        create_app(settings, provider_transport=transport),
        headers={"Origin": settings.frontend_origin},
    )


def signup_form():
    return {
        "full_name": "  Executive Fixture  ",
        "email": f"New+{uuid4().hex}@Example.test",
        "password": PASSWORD,
        "password_confirmation": PASSWORD,
    }


def register(client, fixture):
    response = client.post(f"{API}/auth/register", json=fixture)
    assert response.status_code == 201, response.text
    assert response.json() == {"destination": "/setup"}
    profile = client.get(f"{API}/dashboard")
    assert profile.status_code == 200, profile.text
    return profile.json(), response


def login(client, email, password):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def test_registration_provisions_one_owner_with_no_admin_grant(account_environment):
    settings, engine = account_environment
    form = signup_form()

    with client_for(settings) as client:
        for changes in (
            {"email": "name..with..dots@example.test"},
            {"email": "fake@bad-.example.test"},
            {"password": "short", "password_confirmation": "short"},
            {"password": "password1234567890", "password_confirmation": "password1234567890"},
            {"password_confirmation": NEXT_PASSWORD},
            {"role": "administrator", "setup_pending": False},
            {"full_name": "   "},
        ):
            response = client.post(f"{API}/auth/register", json={**form, **changes})
            assert response.status_code == 422, response.text
            assert PASSWORD not in response.text
        assert client.get(f"{API}/dashboard").status_code == 401
        assert (
            client.post(
                f"{API}/auth/register", json=form, headers={"Origin": "http://localhost:5000"}
            ).status_code
            == 403
        )

        data, response = register(client, form)
        active = data["active_workspace"]
        assert active["role"] == "executive" and active["is_owner"] is True
        assert data["member_count"] == 1 and data["audit_events"] is None
        assert data["workspaces"] == [active] and data["meeting_visibility"] == "private"
        assert data["user"] == {
            "full_name": "Executive Fixture",
            "email": form["email"].lower(),
            "timezone": "Asia/Kolkata",
            "setup_pending": True,
            "onboarding_step": 0,
            "has_password": True,
            "local_email_verified": False,
            "local_account_mail": settings.account_mail_port is not None,
        }
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=lax" in cookie
        token = client.cookies[COOKIE_NAME]

        duplicate = {**form, "email": " " + form["email"].upper() + " "}
        assert client.post(f"{API}/auth/register", json=duplicate).status_code == 409
        assert client.cookies[COOKIE_NAME] == token
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == form["email"].lower()))
            assert user.password_hash != PASSWORD and verify_password(PASSWORD, user.password_hash)
            workspace = db.get(Workspace, UUID(active["id"]))
            assert workspace.owner_id == user.id
            membership = db.get(WorkspaceMembership, (workspace.id, user.id))
            assert membership.role == "executive"
            assert db.get(LoginSession, digest(token)) is not None
            assert db.get(LoginSession, token) is None
            assert set(
                db.scalars(select(AuditEvent.action).where(AuditEvent.workspace_id == workspace.id))
            ) == {"account_registered", "signed_in", "registration_rejected"}


def test_concurrent_registration_cannot_leave_extra_workspaces(account_environment):
    settings, engine = account_environment
    form = signup_form()

    def submit():
        with client_for(settings) as client:
            return client.post(f"{API}/auth/register", json=form).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: submit(), range(2))) == [201, 409]
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == form["email"].lower()))
        assert db.scalar(select(func.count()).where(Workspace.owner_id == user.id)) == 1
        assert db.scalar(select(func.count()).where(WorkspaceMembership.user_id == user.id)) == 1


def test_unrelated_users_cannot_access_workspace_or_conversation(account_environment):
    settings, engine = account_environment
    with client_for(settings) as owner, client_for(settings) as outsider:
        assert outsider.post(f"{API}/me/profile", json={"full_name": "Visitor"}).status_code == 401
        first, _ = register(owner, signup_form())
        second, _ = register(outsider, signup_form())
        first_workspace = first["active_workspace"]["id"]
        second_workspace = second["active_workspace"]["id"]
        assert first_workspace != second_workspace
        conversation = owner.post(f"{API}/assistant/conversations", json={})
        assert conversation.status_code == 201, conversation.text
        thread = f"{API}/assistant/conversations/{conversation.json()['id']}"
        assert owner.get(thread).status_code == 200
        assert outsider.get(thread).status_code == 404
        assert outsider.get(f"{API}/assistant/conversations").json() == []
        assert (
            outsider.post(
                f"{API}/workspaces/switch", json={"workspace_id": first_workspace}
            ).status_code
            == 403
        )
        assert (
            outsider.post(
                f"{API}/workspace/policy", json={"meeting_visibility": "workspace"}
            ).status_code
            == 403
        )
        assert (
            outsider.post(
                f"{API}/me/profile", json={"full_name": "Spoof", "role": "administrator"}
            ).status_code
            == 422
        )
        report = outsider.get(f"{API}/dashboard").json()
        assert report["active_workspace"]["id"] == second_workspace
        assert report["active_workspace"]["role"] == "executive" and report["audit_events"] is None
        assert owner.get(f"{API}/dashboard").json()["user"]["full_name"] == "Executive Fixture"
        with Session(engine) as db:
            denied = select(func.count()).where(AuditEvent.action == "authorization_denied")
            assert db.scalar(denied.where(AuditEvent.workspace_id == UUID(second_workspace))) == 2
            assert db.scalar(denied.where(AuditEvent.workspace_id == UUID(first_workspace))) == 0


def test_profile_and_password_change_require_authorization_and_rotate_sessions(account_environment):
    settings, engine = account_environment
    with client_for(settings) as first, client_for(settings) as second:
        form = signup_form()
        profile, _ = register(first, form)
        workspace = UUID(profile["active_workspace"]["id"])
        assert login(second, form["email"], "incorrect").status_code == 401
        assert login(second, form["email"], PASSWORD.strip()).status_code == 401
        assert login(second, form["email"], PASSWORD).status_code == 204
        stale = second.cookies[COOKIE_NAME]
        before = first.cookies[COOKIE_NAME]
        assert (
            first.post(f"{API}/me/profile", json={"full_name": "New Display Name"}).status_code
            == 204
        )
        assert second.get(f"{API}/dashboard").json()["user"]["full_name"] == "New Display Name"

        route = f"{API}/me/password"
        change = {
            "current_password": PASSWORD,
            "password": NEXT_PASSWORD,
            "password_confirmation": NEXT_PASSWORD,
        }
        assert (
            first.post(route, json=change, headers={"Origin": "http://localhost:5000"}).status_code
            == 403
        )
        assert first.post(route, json={**change, "current_password": "wrong"}).status_code == 403
        assert first.post(route, json=change).status_code == 204
        assert first.cookies[COOKIE_NAME] != before
        assert first.get(f"{API}/dashboard").status_code == 200
        assert second.get(f"{API}/dashboard").status_code == 401
        second.cookies.clear()
        second.cookies.set(COOKIE_NAME, before)
        assert second.get(f"{API}/dashboard").status_code == 401
        second.cookies.clear()
        second.cookies.set(COOKIE_NAME, stale)
        assert second.get(f"{API}/dashboard").status_code == 401
        assert login(second, form["email"], PASSWORD).status_code == 401
        assert login(second, form["email"], NEXT_PASSWORD).status_code == 204
        assert first.post(f"{API}/auth/logout").status_code == 204
        assert first.get(f"{API}/dashboard").status_code == 401
        with Session(engine) as db:
            actions = set(
                db.scalars(select(AuditEvent.action).where(AuditEvent.workspace_id == workspace))
            )
            assert {
                "profile_updated",
                "sign_in_failed",
                "password_change_failed",
                "password_changed",
                "authorization_denied",
                "signed_out",
            } <= actions


def test_google_sign_up_is_identity_only_and_cannot_claim_an_existing_account(account_environment):
    settings, engine = account_environment
    settings = settings.model_copy(
        update={
            "google_client_id": "google-test",
            "google_client_secret": SecretStr("synthetic-secret"),
        }
    )
    address = signup_form()["email"].lower()
    identity = {
        "sub": uuid4().hex,
        "email": address,
        "name": "Google Fixture",
        "email_verified": True,
    }

    def google(request):
        if request.url.host == "oauth2.googleapis.com":
            assert "code_verifier=" in request.content.decode()
            return httpx.Response(
                200, json={"access_token": "fixture", "expires_in": 3600, "token_type": "Bearer"}
            )
        assert request.url.host == "openidconnect.googleapis.com"
        assert request.headers.get("authorization") == "Bearer fixture"
        return httpx.Response(200, json=identity)

    with (
        client_for(settings, httpx.MockTransport(google)) as client,
        client_for(settings) as other,
    ):

        def attempt(purpose, viewer=client):
            start = viewer.post(f"{API}/integrations/google/start", json={"purpose": purpose})
            assert start.status_code == 200, start.text
            params = parse_qs(urlsplit(start.json()["url"]).query)
            assert params["code_challenge_method"] == ["S256"]
            assert set(params["scope"][0].split()) == (
                {"openid", "email", "profile"} if purpose == "signup" else {"openid", "email"}
            )
            return {"state": params["state"][0], "code": "synthetic-code"}

        def complete(data, viewer=client):
            return viewer.post(f"{API}/integrations/google/callback", json=data).json()[
                "destination"
            ]

        existing = {**signup_form(), "email": address}
        local, _ = register(other, existing)
        assert complete(attempt("signup")) == "/login?oauth=failed"
        assert client.get(f"{API}/dashboard").status_code == 401
        assert other.get(f"{API}/dashboard").json()["active_workspace"] == local["active_workspace"]
        identity["email"] = signup_form()["email"].lower()
        identity["email_verified"] = False
        assert complete(attempt("signup")) == "/login?oauth=failed"
        identity["email_verified"] = True
        callback = attempt("signup")
        assert complete(callback, other).endswith("oauth=failed")
        assert complete(callback) == "/setup"
        assert complete(callback).endswith("oauth=failed")
        first = client.get(f"{API}/dashboard").json()
        assert first["user"]["full_name"] == "Google Fixture"
        assert first["user"]["setup_pending"] and not first["user"]["has_password"]
        assert (
            first["active_workspace"]["role"] == "executive"
            and first["active_workspace"]["is_owner"]
        )
        assert client.post(f"{API}/integrations/google/unlink").status_code == 409
        assert client.post(f"{API}/auth/logout").status_code == 204
        assert complete(attempt("signin")) == "/setup"
        assert (
            client.get(f"{API}/dashboard").json()["active_workspace"] == first["active_workspace"]
        )
        with Session(engine) as db:
            link = db.get(GoogleIdentity, identity["sub"])
            assert db.get(User, link.user_id).email == identity["email"]
            assert (
                db.scalar(select(func.count()).where(ProviderConnection.owner_id == link.user_id))
                == 0
            )
