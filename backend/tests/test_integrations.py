import json
import os
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.assistant_graph import WorkspaceContext, build_graph, run_graph_turn
from app.integration_models import ProviderConnection
from app.integration_providers import ProviderError, Providers
from app.main import create_app
from app.openai_provider import OpenAIProvider
from app.provision import provision_member
from app.settings import Settings

BASE = "/api/v1/integrations"


@pytest.mark.parametrize("foreign_page", [False, True])
def test_microsoft_calendar_checks_next_page_without_leaking_credentials(foreign_page):
    start = datetime(2034, 1, 1, 10, tzinfo=UTC)
    end = start + timedelta(hours=1)
    calls = []

    def upstream(request):
        assert request.url.host == "graph.microsoft.com"
        assert request.headers["authorization"] == "Bearer synthetic"
        assert request.headers["prefer"] == 'outlook.timezone="UTC"'
        calls.append(request)
        event = {
            "id": "busy-event",
            "start": {"dateTime": "2034-01-01T10:15:00"},
            "end": {"dateTime": "2034-01-01T10:45:00"},
        }
        if "$skiptoken" in request.url.params:
            return httpx.Response(200, json={"value": [event]})
        host = "example.test" if foreign_page else "graph.microsoft.com"
        return httpx.Response(
            200,
            json={
                "value": [{**event, "showAs": "free"}],
                "@odata.nextLink": f"https://{host}/v1.0/me/calendar/calendarView?$skiptoken=next",
            },
        )

    providers = Providers(Settings(), httpx.MockTransport(upstream))
    if foreign_page:
        with pytest.raises(ProviderError, match="invalid calendar page"):
            providers.calendar_busy("microsoft", "synthetic", start, end)
        assert len(calls) == 1
    else:
        assert providers.calendar_busy("microsoft", "synthetic", start, end) == [
            {"starts_at": "2034-01-01T10:15:00Z", "ends_at": "2034-01-01T10:45:00Z"}
        ]
        assert len(calls) == 2


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def test_openai_responses_contract_and_tool_allowlist():
    results = iter(["workspace_summary", "search_knowledge", "send_email"])
    seen = []

    def provider(request):
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["authorization"] == "Bearer fixture-openai"
        payload = json.loads(request.content)
        assert payload["store"] is False and payload["tools"][0]["strict"] is True
        assert payload["parallel_tool_calls"] is False
        assert "PRIVATE CHAT HISTORY" not in request.content.decode()
        seen.append(payload["input"])
        action = next(results)
        step = {"action": action}
        if action == "search_knowledge":
            step["text"] = "approved equipment budget"
        content = json.dumps({"steps": [step]})
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {"type": "function_call", "name": "assistant_plan", "arguments": content}
                ],
            },
        )

    settings = Settings(assistant_provider="openai", openai_api_key="fixture-openai")
    adapter = OpenAIProvider(settings, httpx.MockTransport(provider))
    graph = build_graph(adapter)
    result = run_graph_turn(
        graph,
        "Could you describe this workspace?",
        [],
        WorkspaceContext("Fixture", "executive", 2, "private"),
    )
    assert "Membership count: 2" in result.text
    from app.assistant_graph import ConversationTurn

    assert (
        adapter.decide(
            "Find the equipment amount",
            [
                ConversationTurn("user", "Follow up on this equipment request"),
                ConversationTurn("answer", "PRIVATE CHAT HISTORY"),
            ],
        )["action"]
        == "search_knowledge"
    )
    assert "Follow up on this equipment request" in seen[1]
    with pytest.raises(HTTPException):
        adapter.decide("Unrecognized request", [])
    assert len(seen) == 3


@pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Requires disposable PostgreSQL."
)
def test_oauth_identity_scope_and_approved_provider_writes():
    settings = Settings(
        google_client_id="google-fixture",
        google_client_secret="fixture-secret",
        microsoft_client_id="graph-fixture",
        microsoft_client_secret="fixture-secret",
        integration_token_key=Fernet.generate_key().decode(),
    )
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    email = f"providers-{uuid4().hex[:8]}@example.test"
    secret = "local-provider-fixture"
    owner_slug = "providers-" + uuid4().hex[:8]
    origin = {"Origin": settings.frontend_origin}
    seen, challenges = [], {}
    graph_message = {
        "id": "graph/1",
        "conversationId": "conversation/1",
        "subject": "Graph fixture",
        "from": {"emailAddress": {"address": "sender@example.test"}},
        "replyTo": [{"emailAddress": {"address": "fixture@example.test"}}],
        "body": {"contentType": "text", "content": "Synthetic Outlook context"},
    }
    etag = '"fixture-v2"'

    def upstream(request):
        method, path, host = request.method, request.url.path, request.url.host
        if path.endswith("/token"):
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["authorization_code"]:
                verifier = form["code_verifier"][0]
                assert challenges[form["code"][0]] == urlsafe_b64encode(
                    sha256(verifier.encode()).digest(),
                ).decode().rstrip("=")
            else:
                assert form["refresh_token"] == ["synthetic-refresh"]
            return httpx.Response(
                200,
                json={
                    "access_token": "synthetic-access",
                    "token_type": "Bearer",
                    "refresh_token": "synthetic-refresh",
                    "expires_in": 3600,
                },
            )
        assert request.headers["authorization"] == "Bearer synthetic-access"
        if path.endswith("/userinfo"):
            return httpx.Response(
                200, json={"sub": "subject-" + email, "email": email, "email_verified": True}
            )
        if path.endswith("/me"):
            return httpx.Response(200, json={"id": "graph-" + email, "mail": email})
        if path.endswith("/messages") and host == "www.googleapis.com":
            return httpx.Response(200, json={"messages": [{"id": "message1"}]})
        if path.endswith("/message1"):
            return httpx.Response(
                200,
                json={
                    "snippet": "Synthetic Gmail",
                    "payload": {
                        "headers": [
                            {"name": "Subject", "value": "Google fixture"},
                            {"name": "From", "value": email},
                        ]
                    },
                },
            )
        if path.endswith("/inbox/messages"):
            return httpx.Response(200, json={"value": [graph_message]})
        if path == "/v1.0/me/messages":
            if "$search" in request.url.params:
                assert request.url.params["$search"] == '"subject:Graph"'
                if ("microsoft", "expired-search") not in seen:
                    seen.append(("microsoft", "expired-search"))
                    return httpx.Response(401)
            else:
                assert request.url.params["$filter"] == "conversationId eq 'conversation/1'"
                assert request.headers["prefer"] == 'outlook.body-content-type="text"'
            return httpx.Response(200, json={"value": [graph_message]})
        if path == "/v1.0/me/messages/graph/1":
            assert request.url.raw_path.startswith(b"/v1.0/me/messages/graph%2F1?")
            return httpx.Response(200, json=graph_message)
        if path == "/v1.0/me/messages/graph/1/reply":
            assert method == "POST" and b"graph%2F1" in request.url.raw_path
            body = json.loads(request.content)["message"]["body"]
            assert body["contentType"] == "Text" and "Graph fixture" in body["content"]
            seen.append(("microsoft", "reply"))
            return httpx.Response(202)
        if path.endswith("/calendarView"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "id": "abc",
                            "subject": "Graph meeting",
                            "isOrganizer": True,
                            "@odata.etag": etag,
                            "start": {"dateTime": "2034-01-01T10:00:00"},
                            "end": {"dateTime": "2034-01-01T11:00:00"},
                        }
                    ]
                },
            )
        if method == "GET" and path.endswith("/events/abc"):
            return httpx.Response(
                200,
                json={
                    "etag": etag,
                    "organizer": {"self": True},
                    "@odata.etag": etag,
                    "isOrganizer": True,
                },
            )
        if method == "GET" and path.endswith("/events"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "abc",
                            "summary": "Google meeting",
                            "organizer": {"self": True},
                            "etag": etag,
                            "start": {"dateTime": "2034-01-01T10:00:00Z"},
                            "end": {"dateTime": "2034-01-01T11:00:00Z"},
                        }
                    ]
                },
            )
        if path.endswith("/messages/send"):
            raw = urlsafe_b64decode(json.loads(request.content)["raw"]).decode()
            seen.append((provider_from(host), "mail"))
            if "Time out" in raw:
                raise httpx.ReadTimeout("synthetic failure", request=request)
            assert "To: fixture@example.test" in raw and "Message-ID:" in raw
            return httpx.Response(200, json={"id": "gmail-accepted"})
        if path.endswith("/sendMail"):
            seen.append((provider_from(host), "mail"))
            assert (
                json.loads(request.content)["message"]["toRecipients"][0]["emailAddress"]["address"]
                == "fixture@example.test"
            )
            return httpx.Response(202)
        if path.endswith("/events") and method == "POST":
            seen.append((provider_from(host), "calendar"))
            body = json.loads(request.content)
            assert body["id" if host == "www.googleapis.com" else "transactionId"]
            return httpx.Response(201, json={"id": "created-calendar"})
        if method in {"PATCH", "DELETE"} and path.endswith("/events/abc"):
            assert request.headers["if-match"] == etag
            seen.append((provider_from(host), method))
            return (
                httpx.Response(200, json={"id": "abc"})
                if method == "PATCH"
                else httpx.Response(204)
            )
        pytest.fail(f"Unexpected synthetic provider call: {method} {host} {path}")

    def provider_from(host):
        return "google" if host == "www.googleapis.com" else "microsoft"

    try:
        peer = "peer-" + email
        with Session(engine) as db:
            provision_member(
                db,
                email=email,
                full_name="Provider Fixture",
                slug=owner_slug,
                workspace_name="Providers",
                role="executive",
                password=secret,
            )
            provision_member(
                db,
                email=peer,
                full_name="Provider Peer",
                slug=owner_slug,
                workspace_name=None,
                role="executive",
                password=secret,
            )
            db.commit()
        app = create_app(settings)
        with TestClient(app) as client:
            app.state.providers = Providers(settings, httpx.MockTransport(upstream))
            with TestClient(app) as other:
                app.state.providers = Providers(settings, httpx.MockTransport(upstream))

                def login(browser, account):
                    assert (
                        browser.post(
                            "/api/v1/auth/login",
                            headers=origin,
                            json={"email": account, "password": secret},
                        ).status_code
                        == 204
                    )

                def begin(browser, provider, purpose):
                    data = ok(
                        browser.post(
                            f"{BASE}/{provider}/start", headers=origin, json={"purpose": purpose}
                        )
                    )
                    params = parse_qs(urlsplit(data["url"]).query)
                    assert params["code_challenge_method"] == ["S256"]
                    code = uuid4().hex
                    challenges[code] = params["code_challenge"][0]
                    return {"code": code, "state": params["state"][0]}

                def callback(browser, provider, data):
                    return ok(browser.post(f"{BASE}/{provider}/callback", json=data))["destination"]

                login(client, email)
                login(other, peer)
                assert (
                    client.post(f"{BASE}/google/start", json={"purpose": "connect"}).status_code
                    == 403
                )
                attempt = begin(client, "google", "link")
                assert "failed" in callback(other, "google", attempt)
                assert callback(client, "google", attempt).endswith("connected")
                assert "failed" in callback(client, "google", attempt)
                assert client.post("/api/v1/auth/logout", headers=origin).status_code == 204
                assert callback(client, "google", begin(client, "google", "signin")) == "/"
                assert ok(client.get("/api/v1/dashboard"))["user"]["email"] == email

                def proposal(provider, payload):
                    return ok(
                        client.post(
                            f"{BASE}/{provider}/propose",
                            headers=origin,
                            json={"request_id": str(uuid4()), "payload": payload},
                        ),
                        201,
                    )

                def decide(
                    item, decision="approve", browser=client, expected=200, fingerprint=None
                ):
                    return ok(
                        browser.post(
                            f"{BASE}/approvals/{item['id']}/decision",
                            headers=origin,
                            json={
                                "decision": decision,
                                "fingerprint": fingerprint or item["fingerprint"],
                            },
                        ),
                        expected,
                    )

                mail = {
                    "action": "send_email",
                    "recipient": "fixture@example.test",
                    "subject": "Synthetic subject",
                    "body": "Synthetic email body",
                }
                for provider in ("google", "microsoft"):
                    assert callback(client, provider, begin(client, provider, "connect")).endswith(
                        "connected"
                    )
                    assert other.get(f"{BASE}/{provider}/records/inbox").status_code == 409
                    assert ok(client.get(f"{BASE}/{provider}/records/inbox"))[0][
                        "subject"
                    ].endswith("fixture")
                    assert ok(client.get(f"{BASE}/{provider}/records/calendar"))[0]["editable"]
                    with Session(engine) as db:
                        row = db.scalar(
                            select(ProviderConnection).where(
                                ProviderConnection.provider == provider
                            )
                        )
                        assert "synthetic" not in row.encrypted_token
                        row.expires_at = datetime.now(UTC)
                        db.commit()
                    pending = proposal(provider, mail)
                    assert (provider, "mail") not in seen
                    decide(pending, browser=other, expected=404)
                    decide(pending, fingerprint="0" * 64, expected=409)
                    assert decide(pending)["status"] == "sent"
                    assert (
                        decide(pending)["status"] == "sent" and seen.count((provider, "mail")) == 1
                    )
                    cal = proposal(
                        provider,
                        {
                            "action": "create_event",
                            "title": "Approved event",
                            "starts_at": "2034-01-01T12:00:00Z",
                            "ends_at": "2034-01-01T13:00:00Z",
                            "attendees": [],
                        },
                    )
                    assert (provider, "calendar") not in seen
                    assert decide(cal)["status"] == "sent"
                    edit = proposal(
                        provider,
                        {
                            **cal["payload"],
                            "action": "update_event",
                            "event_id": "abc",
                            "revision": etag,
                        },
                    )
                    assert decide(edit)["status"] == "sent"
                    cancel = proposal(
                        provider, {"action": "cancel_event", "event_id": "abc", "revision": etag}
                    )
                    assert decide(cancel)["status"] == "sent"
                review = proposal(
                    "google", {"action": "cancel_event", "event_id": "abc", "revision": '"old"'}
                )
                assert decide(review)["status"] == "failed"
                lost = proposal("google", {**mail, "subject": "Time out"})
                assert decide(lost)["status"] == decide(lost)["status"] == "unknown"
                assert seen.count(("google", "mail")) == 2

                def graph_thread(browser):
                    return browser.get(
                        f"{BASE}/microsoft/outlook/thread", params={"key": "conversation/1"}
                    )

                assert graph_thread(other).status_code == 409
                assert (
                    ok(
                        client.get(f"{BASE}/microsoft/records/inbox", params={"q": "subject:Graph"})
                    )[0]["thread_id"]
                    == "conversation/1"
                )
                assert (
                    ok(graph_thread(client))["messages"][0]["body"] == "Synthetic Outlook context"
                )
                response = client.post(
                    f"{BASE}/microsoft/outlook/thread/draft",
                    headers=origin,
                    params={"key": "conversation/1", "message": "graph/1"},
                )
                draft = {"action": "send_email", **ok(response)}
                assert draft["recipient"] == "fixture@example.test"
                wrong = proposal("microsoft", {**draft, "recipient": "other@example.test"})
                assert decide(wrong)["status"] == "failed"
                approved = proposal("microsoft", draft)
                assert ("microsoft", "reply") not in seen
                assert decide(approved)["status"] == decide(approved)["status"] == "sent"
                assert seen.count(("microsoft", "reply")) == 1

                interval = {"starts_at": "2034-01-01T10:15:00Z", "ends_at": "2034-01-01T10:45:00Z"}
                assert not ok(
                    client.get(f"{BASE}/microsoft/calendar/availability", params=interval)
                )["available"]
                overlap = proposal(
                    "microsoft",
                    {
                        "action": "create_event",
                        "title": "Conflicting event",
                        "attendees": [],
                        **interval,
                    },
                )
                assert decide(overlap)["status"] == "failed"
                assert seen.count(("microsoft", "calendar")) == 1
                rows = ok(client.get("/api/v1/audit", params={"application": "outlook"}))["events"]
                assert any(row["action"] == "email_sent" and row["mode"] == "mock" for row in rows)

                cut = proposal("microsoft", mail)
                ok(client.post(f"{BASE}/microsoft/disconnect", headers=origin, json={}))
                assert decide(cut, expected=409)
                mail_audit = ok(
                    client.get(
                        "/api/v1/audit",
                        params={
                            "application": "gmail",
                            "category": "email",
                        },
                    )
                )["events"]
                assert (
                    sum(
                        row["status"] == "completed" and row["action"] == "email_sent"
                        for row in mail_audit
                    )
                    == 1
                )
                uncertain = next(row for row in mail_audit if row["approval_id"] == lost["id"])
                assert uncertain["status"] == "unknown" and uncertain["mode"] == "mock"
                assert uncertain["error"] == "The provider outcome has not been confirmed."
                assert "Synthetic email body" not in json.dumps(mail_audit)
    finally:
        engine.dispose()
