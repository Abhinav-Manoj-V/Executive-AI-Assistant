import os
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.application_catalog import APPLICATIONS
from app.integration_models import ProviderConnection
from app.models import AuditEvent, User
from app.provision import provision_member
from app.settings import Settings
from tests.test_accounts import API, client_for, register, signup_form

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run through the isolated PostgreSQL verifier.",
)
APPS = f"{API}/applications"
STEP = f"{API}/onboarding/step"
INTEGRATIONS = f"{API}/integrations"


def cards(client):
    response = client.get(APPS)
    assert response.status_code == 200
    return {item["key"]: item for item in response.json()["applications"]}


def test_onboarding_resume_and_mock_scope():
    settings = Settings(
        google_client_id=None, google_client_secret=None, integration_token_key=None
    )
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url), hide_parameters=True)
    with client_for(settings) as first, client_for(settings) as second:
        assert first.get(APPS).status_code == 401
        form = signup_form()
        first_profile, _ = register(first, form)
        other, _ = register(second, signup_form())
        workspace = first_profile["active_workspace"]["id"]
        payload = {"workspace_id": workspace}
        assert first.post(STEP, json={"step": 3}).status_code == 409
        assert first.post(STEP, json={"step": 1}).json() == {"step": 1, "pending": True}
        assert cards(first)["gmail"]["status"] == "unavailable"
        assert cards(first)["gmail"]["can_connect"] is False
        assert first.post(f"{APPS}/gmail/connect", json=payload).status_code == 503
        assert first.post(f"{APPS}/gmail/mock", json=payload).status_code == 200
        assert cards(first)["gmail"]["status"] == "mock"
        assert cards(first)["gmail"]["connected_email"] == "demo@example.test"
        assert cards(second)["gmail"]["connected_email"] is None
        assert cards(first)["slack"]["status"] == "unavailable"
        assert first.post(f"{APPS}/slack/mock", json=payload).status_code == 404
        assert (
            first.post(
                f"{APPS}/gmail/mock", json={"workspace_id": other["active_workspace"]["id"]}
            ).status_code
            == 409
        )
        assert second.get(f"{API}/dashboard").json()["user"]["onboarding_step"] == 0

        with Session(engine) as db:
            secondary = provision_member(
                db,
                email=form["email"].lower(),
                full_name="Secondary",
                slug="other-" + workspace,
                workspace_name="Second workspace",
                role="executive",
                password=None,
            )
            db.commit()
        assert (
            first.post(
                f"{API}/workspaces/switch", json={"workspace_id": str(secondary)}
            ).status_code
            == 204
        )
        assert cards(first)["gmail"]["connected_email"] is None
        assert first.post(f"{API}/workspaces/switch", json=payload).status_code == 204
        assert cards(first)["gmail"]["status"] == "mock"
        assert first.post(f"{API}/auth/logout").status_code == 204
        assert (
            first.post(
                f"{API}/auth/login", json={"email": form["email"], "password": form["password"]}
            ).status_code
            == 204
        )
        assert first.get(f"{API}/dashboard").json()["user"]["onboarding_step"] == 1
        assert first.post(STEP, json={"step": 2}).status_code == 200
        assert first.post(STEP, json={"step": 3}).json() == {"step": 3, "pending": False}
        assert first.post(STEP, json={"step": 3}).json() == {"step": 3, "pending": False}
        assert first.get(f"{API}/dashboard").json()["user"]["setup_pending"] is False
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == form["email"].lower()))
            assert user.onboarding_completed_at is not None
            assert (
                db.scalars(
                    select(ProviderConnection).where(ProviderConnection.owner_id == user.id)
                ).all()
                == []
            )
            events = list(
                db.scalars(select(AuditEvent.action).where(AuditEvent.actor_id == user.id))
            )
            assert events.count("onboarding_completed") == 1
            assert "gmail_mock_enabled" in events
    engine.dispose()


def test_independent_consent_scopes_refresh_sync_errors_and_disconnect():
    settings = Settings(
        google_client_id="synthetic-google",
        google_client_secret=SecretStr("fixture"),
        microsoft_client_id="synthetic-microsoft",
        microsoft_client_secret=SecretStr("fixture"),
        integration_token_key=SecretStr(Fernet.generate_key().decode()),
    )
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url), hide_parameters=True)
    gmail = APPLICATIONS["gmail"]
    grants = {"gmail": gmail.oauth_scopes(), "drive": APPLICATIONS["google_drive"].oauth_scopes()}
    grants["gmail-partial"] = (*gmail.oauth_scopes()[:2], gmail.permissions[0])
    grants["bundle"] = (*gmail.oauth_scopes(), *APPLICATIONS["google_calendar"].permissions)
    grants["outlook"] = APPLICATIONS["outlook"].oauth_scopes()
    grants["outlook-revoked"] = ("offline_access", "User.Read")

    def transport(request):
        if request.url.path.endswith("/token"):
            fields = parse_qs(request.content.decode())
            refreshed = (
                "outlook-revoked"
                if request.url.host == "login.microsoftonline.com"
                else "gmail-partial"
            )
            code = fields.get("code", [refreshed])[0]
            return httpx.Response(
                200,
                json={
                    "access_token": code,
                    "refresh_token": "local-fixture",
                    "token_type": "Bearer",
                    "expires_in": 120,
                    "scope": " ".join(grants[code]),
                },
            )
        if request.url.path == "/v1/userinfo":
            return httpx.Response(
                200,
                json={
                    "sub": "test-google-subject",
                    "email": "google@example.test",
                    "email_verified": True,
                },
            )
        if request.url.path == "/v1.0/me":
            return httpx.Response(200, json={"id": "test-graph", "mail": "outlook@example.test"})
        if request.url.path.endswith("/messages"):
            return httpx.Response(200, json={"messages": []})
        pytest.fail("Unexpected synthetic provider endpoint")

    with (
        client_for(settings, httpx.MockTransport(transport)) as client,
        client_for(settings) as peer,
    ):
        form = signup_form()
        profile, _ = register(client, form)
        register(peer, signup_form())
        payload = {"workspace_id": profile["active_workspace"]["id"], "return_to_setup": True}
        for key in ("gmail_read", "outlook_read"):
            assert (
                client.post(f"{API}/permissions/{key}", json={"decision": "grant"}).status_code
                == 200
            )

        def begin(key, code):
            response = client.post(f"{APPS}/{key}/connect", json=payload)
            assert response.status_code == 200, response.text
            params = parse_qs(urlsplit(response.json()["url"]).query)
            assert params["code_challenge_method"] == ["S256"]
            assert set(params["scope"][0].split()) == set(APPLICATIONS[key].oauth_scopes())
            return {"state": params["state"][0], "code": code}

        def finish(data, provider="google", browser=client):
            return browser.post(f"{INTEGRATIONS}/{provider}/callback", json=data).json()[
                "destination"
            ]

        attempt = begin("gmail", "gmail")
        assert finish(attempt, browser=peer).endswith("failed")
        assert finish(attempt) == "/setup?oauth=connected"
        assert finish(attempt).endswith("failed")
        assert cards(client)["gmail"]["status"] == "live"
        gmail_draft = {
            "action": "send_email",
            "recipient": "fixture@example.test",
            "subject": "Approved receipt fixture",
            "body": "Never dispatch after revocation.",
        }
        draft_request = {"request_id": str(uuid4()), "payload": gmail_draft}
        proposals = f"{INTEGRATIONS}/google/propose"
        assert client.post(proposals, json=draft_request).status_code == 403
        assert (
            client.post(f"{API}/permissions/gmail_write", json={"decision": "grant"}).status_code
            == 200
        )
        approval = client.post(proposals, json=draft_request).json()
        old_url = f"{INTEGRATIONS}/approvals/{approval['id']}"
        edit_request = {
            "request_id": str(uuid4()),
            "payload": {**gmail_draft, "subject": "Changed exact subject"},
        }
        edited = client.post(old_url + "/edit", json=edit_request)
        assert edited.status_code == 201, edited.text
        replay = client.post(old_url + "/edit", json=edit_request)
        assert replay.status_code == 201 and replay.json() == edited.json()
        reused = client.post(
            old_url + "/edit",
            json={**edit_request, "payload": {**gmail_draft, "subject": "Different subject"}},
        )
        assert reused.status_code == 409
        assert client.post(proposals, json=edit_request).status_code == 409
        assert (
            client.post(
                old_url + "/decision",
                json={
                    "fingerprint": approval["fingerprint"],
                    "decision": "approve",
                },
            ).status_code
            == 409
        )
        assert (
            client.post(f"{API}/permissions/gmail_write", json={"decision": "revoke"}).status_code
            == 200
        )
        new_url = f"{INTEGRATIONS}/approvals/{edited.json()['id']}/decision"
        assert (
            client.post(
                new_url,
                json={
                    "fingerprint": edited.json()["fingerprint"],
                    "decision": "approve",
                },
            ).status_code
            == 403
        )
        assert cards(client)["google_calendar"]["status"] == "disconnected"
        assert cards(peer)["gmail"]["status"] == "disconnected"
        assert finish(begin("google_drive", "drive")) == "/setup?oauth=connected"
        assert finish(begin("outlook", "outlook"), "microsoft") == "/setup?oauth=connected"
        assert cards(client)["outlook"]["connected_email"] == "outlook@example.test"
        assert cards(client)["microsoft_calendar"]["status"] == "disconnected"
        assert cards(client)["google_drive"]["last_synced_at"] is None
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == form["email"].lower()))
            owner_id = user.id
            row = db.scalar(
                select(ProviderConnection).where(
                    ProviderConnection.owner_id == owner_id,
                    ProviderConnection.application == "gmail",
                )
            )
            assert "local-fixture" not in row.encrypted_token
            outlook = db.scalar(
                select(ProviderConnection).where(
                    ProviderConnection.owner_id == owner_id,
                    ProviderConnection.application == "outlook",
                )
            )
            row.expires_at = outlook.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
        assert client.get(f"{INTEGRATIONS}/microsoft/records/inbox").status_code == 403
        assert cards(client)["outlook"]["status"] == "disconnected"
        assert cards(client)["gmail"]["credential"] == "refresh_available"
        assert client.get(f"{INTEGRATIONS}/google/records/inbox").status_code == 200
        refreshed = cards(client)["gmail"]
        assert refreshed["last_synced_at"] and refreshed["credential"] == "valid"
        assert gmail.permissions[1] not in refreshed["permissions"] and refreshed["last_error"]
        cancelled = begin("gmail", "gmail")
        assert finish({**cancelled, "error": "access_denied"}) == "/setup?oauth=failed"
        assert "declined" in cards(client)["gmail"]["last_error"]
        bundle_start = client.post(f"{INTEGRATIONS}/google/start", json={"purpose": "connect"})
        bundle_state = parse_qs(urlsplit(bundle_start.json()["url"]).query)["state"][0]
        assert finish({"state": bundle_state, "code": "bundle"}).endswith("connected")
        assert cards(client)["google_calendar"]["shared"]
        pending = begin("gmail", "gmail")
        assert client.post(f"{APPS}/gmail/disconnect", json=payload).status_code == 200
        assert finish(pending) == "/setup?oauth=failed"
        assert cards(client)["gmail"]["status"] == "disconnected"
        assert client.get(f"{INTEGRATIONS}/google/records/inbox").status_code == 409
        assert cards(client)["google_calendar"]["status"] == "live"
        assert cards(client)["google_drive"]["status"] == "live"
        with Session(engine) as db:
            audit = set(
                db.scalars(select(AuditEvent.action).where(AuditEvent.actor_id == owner_id))
            )
            assert {
                "gmail_permissions_changed",
                "gmail_disconnected",
                "gmail_authorization_failed",
            } <= audit
    engine.dispose()
