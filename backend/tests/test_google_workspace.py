import json
import os
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet

from app.application_catalog import APPLICATIONS
from app.google_workspace import google_calendar_busy
from app.settings import Settings
from tests.test_accounts import API, client_for, register, signup_form
from tests.test_capabilities import choose
from tests.test_integrations import ok

APPS = API + "/applications"
GOOGLE = API + "/integrations/google"
DECISIONS = API + "/integrations/approvals"


def test_calendar_busy_checks_all_day_transparency_pagination_and_touching_intervals():
    calls = []

    def fetch(method, _url, **options):
        assert method == "GET"
        cursor = options["params"].get("pageToken")
        calls.append(cursor)
        if not cursor:
            return {
                "timeZone": "Asia/Kolkata",
                "nextPageToken": "next",
                "items": [
                    {
                        "id": "old",
                        "start": {"dateTime": "2030-08-15T05:00:00Z"},
                        "end": {"dateTime": "2030-08-15T06:00:00Z"},
                    },
                    {
                        "id": "free",
                        "transparency": "transparent",
                        "start": {"date": "2030-08-15"},
                        "end": {"date": "2030-08-16"},
                    },
                    {"id": "ignored", "status": "cancelled"},
                ],
            }, {}
        return {
            "timeZone": "Asia/Kolkata",
            "items": [
                {"id": "all-day", "start": {"date": "2030-08-15"}, "end": {"date": "2030-08-16"}},
                {"id": "only-a-copy", "attendees": [{"self": True, "responseStatus": "declined"}]},
            ],
        }, {}

    start = datetime(2030, 8, 15, 6, tzinfo=UTC)
    end = datetime(2030, 8, 15, 7, tzinfo=UTC)
    assert google_calendar_busy(fetch, "fixture", start, end) == [
        {"starts_at": start, "ends_at": end}
    ]
    assert calls == [None, "next"]
    assert google_calendar_busy(fetch, "fixture", start, end, exclude="all-day") == []


@pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Use disposable PostgreSQL."
)
def test_google_consent_search_thread_writes_drive_and_revocation():
    settings = Settings(
        google_client_id="google-fixture",
        google_client_secret="fixture-secret",
        integration_token_key=Fernet.generate_key().decode(),
    )
    assert settings.database_url.path.startswith("/phase2_test_")
    applications = ("gmail", "google_calendar", "google_drive")
    parent_headers = [
        {"name": "From", "value": "Demo Sender <demo@example.test>"},
        {"name": "Subject", "value": "Test procurement"},
        {"name": "Message-ID", "value": "<message@example.test>"},
    ]
    sent = []
    calendar_posts = []
    revoked = []
    refreshes = []
    busy = {
        "id": "conflict",
        "start": {"dateTime": "2030-05-06T10:00:00Z"},
        "end": {"dateTime": "2030-05-06T11:00:00Z"},
    }

    def upstream(request):
        path = request.url.path
        if request.url.host == "oauth2.googleapis.com" and path == "/token":
            form = parse_qs(request.content.decode())
            kind = form.get("code", ["gmail"])[0]
            if "refresh_token" in form:
                refreshes.append(form["refresh_token"][0])
            else:
                assert form["redirect_uri"] == [
                    settings.frontend_origin + "/api/integrations/google/callback"
                ]
                assert form.get("code_verifier")
            return httpx.Response(
                200,
                json={
                    "access_token": kind + ("-renewed" if "refresh_token" in form else ""),
                    "refresh_token": kind + "-refresh",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": " ".join(APPLICATIONS[kind].oauth_scopes()),
                },
            )
        if request.url.host == "openidconnect.googleapis.com":
            return httpx.Response(
                200,
                json={
                    "sub": "dedicated-google",
                    "email": "demo-google@example.test",
                    "email_verified": True,
                },
            )
        if path == "/revoke":
            revoked.append(parse_qs(request.content.decode())["token"][0])
            return httpx.Response(200)
        if path.endswith("/messages") and request.method == "GET":
            assert request.url.params.get("q") == "subject:procurement"
            if request.headers["Authorization"] == "Bearer gmail":
                return httpx.Response(401, json={"error": {"message": "expired fixture"}})
            return httpx.Response(200, json={"messages": [{"id": "message", "threadId": "thread"}]})
        if path.endswith("/messages/message"):
            return httpx.Response(
                200,
                json={
                    "id": "message",
                    "threadId": "thread",
                    "payload": {"headers": parent_headers},
                },
            )
        if path.endswith("/threads/thread"):
            return httpx.Response(
                200,
                json={
                    "messages": [
                        {
                            "id": "message",
                            "threadId": "thread",
                            "payload": {
                                "headers": parent_headers,
                                "mimeType": "text/plain",
                                "body": {
                                    "data": urlsafe_b64encode(b"Private fixture body").decode()
                                },
                            },
                        }
                    ]
                },
            )
        if path.endswith("/messages/send"):
            payload = json.loads(request.content)
            assert payload["threadId"] == "thread"
            wire = urlsafe_b64decode(payload["raw"])
            assert b"In-Reply-To: <message@example.test>" in wire
            assert b"References: <message@example.test>" in wire
            assert b"To: demo@example.test" in wire
            sent.append(wire)
            return httpx.Response(200, json={"id": "fixture-sent", "threadId": "thread"})
        if path.endswith("/primary/events") and request.method == "GET":
            return httpx.Response(200, json={"timeZone": "UTC", "items": [busy]})
        if path.endswith("/primary/events") and request.method == "POST":
            calendar_posts.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "calendar-fixture"})
        if path == "/drive/v3/files":
            assert "name contains 'O\\'Neil'" in request.url.params["q"]
            return httpx.Response(
                200,
                json={
                    "files": [
                        {
                            "id": "document",
                            "name": "O'Neil report",
                            "mimeType": "application/vnd.google-apps.document",
                            "capabilities": {"canDownload": True},
                        }
                    ],
                    "nextPageToken": "synthetic-cursor",
                },
            )
        if path == "/drive/v3/files/document":
            return httpx.Response(
                200,
                json={
                    "name": "O'Neil report",
                    "mimeType": "application/vnd.google-apps.document",
                    "capabilities": {"canDownload": True},
                },
            )
        if path.endswith("/document/export"):
            assert request.url.params["mimeType"] == "application/pdf"
            return httpx.Response(200, content=b"%PDF-demo")
        if path == "/drive/v3/files/private":
            return httpx.Response(403)
        raise AssertionError(request.url.path)

    with client_for(settings, httpx.MockTransport(upstream)) as owner, client_for(settings) as peer:
        data, _ = register(owner, signup_form())
        register(peer, signup_form())
        body = {"workspace_id": data["active_workspace"]["id"]}
        for key in applications:
            response = owner.post(f"{APPS}/{key}/connect", json=body)
            params = parse_qs(urlsplit(ok(response)["url"]).query)
            assert params["code_challenge_method"] == ["S256"]
            assert set(params["scope"][0].split()) == set(APPLICATIONS[key].oauth_scopes())
            assert ok(
                owner.post(GOOGLE + "/callback", json={"state": params["state"][0], "code": key})
            )["destination"].endswith("connected")
            assert owner.get(GOOGLE + "/drive/files").status_code == 403
            choose(owner, key + "_write" if key != "google_drive" else "google_drive_read")
            if key != "google_drive":
                choose(owner, key + "_read")
        inbox = ok(owner.get(GOOGLE + "/records/inbox", params={"q": "subject:procurement"}))
        assert inbox[0]["thread_id"] == "thread" and refreshes == ["gmail-refresh"]
        thread = ok(owner.get(GOOGLE + "/gmail/threads/thread"))
        assert thread["messages"][0]["body"] == "Private fixture body"
        assert peer.get(GOOGLE + "/gmail/threads/thread").status_code == 403

        def propose(payload):
            return ok(
                owner.post(
                    GOOGLE + "/propose", json={"request_id": str(uuid4()), "payload": payload}
                ),
                201,
            )

        def decide(item):
            return ok(
                owner.post(
                    f"{DECISIONS}/{item['id']}/decision",
                    json={"decision": "approve", "fingerprint": item["fingerprint"]},
                )
            )

        draft = ok(owner.post(GOOGLE + "/gmail/threads/thread/draft/message", json={}))
        review = propose({"action": "send_email", **draft})
        assert sent == []
        assert decide(review)["status"] == decide(review)["status"] == "sent"
        assert len(sent) == 1

        start, end = busy["start"]["dateTime"], busy["end"]["dateTime"]
        assert not ok(
            owner.get(
                GOOGLE + "/calendar/availability", params={"starts_at": start, "ends_at": end}
            )
        )["available"]
        assert (
            decide(
                propose(
                    {
                        "action": "create_event",
                        "title": "Blocked",
                        "starts_at": start,
                        "ends_at": end,
                    }
                )
            )["status"]
            == "failed"
        )
        assert calendar_posts == []
        assert (
            decide(
                propose(
                    {
                        "action": "create_event",
                        "title": "Available",
                        "starts_at": end,
                        "ends_at": "2030-05-06T12:00:00Z",
                    }
                )
            )["status"]
            == "sent"
        )
        assert len(calendar_posts) == 1

        waiting = propose(
            {
                "action": "create_event",
                "title": "Needs current read permission",
                "starts_at": "2030-05-06T13:00:00Z",
                "ends_at": "2030-05-06T14:00:00Z",
            }
        )
        choose(owner, "google_calendar_read", "revoke")
        blocked = owner.post(
            f"{DECISIONS}/{waiting['id']}/decision",
            json={"decision": "approve", "fingerprint": waiting["fingerprint"]},
        )
        assert blocked.status_code == 403 and len(calendar_posts) == 1

        results = ok(owner.get(GOOGLE + "/drive/files", params={"q": "O'Neil"}))
        assert results["files"][0]["downloadable"] and results["next_page"] == "synthetic-cursor"
        file = owner.get(GOOGLE + "/drive/files/document/download")
        assert file.status_code == 200 and file.content.startswith(b"%PDF")
        assert file.headers["content-disposition"].startswith("attachment;")
        assert owner.get(GOOGLE + "/drive/files/private/download").status_code == 409
        audit = owner.get(API + "/audit?category=email").text
        assert "email_thread_retrieved" in audit and "Private fixture body" not in audit
        assert ok(owner.post(APPS + "/google_drive/revoke", json=body)) == {"saved": True}
        assert revoked == ["google_drive-refresh"]
        cards = {item["key"]: item["status"] for item in ok(owner.get(APPS))["applications"]}
        assert all(cards[key] == "disconnected" for key in applications)
        assert owner.get(GOOGLE + "/gmail/threads/thread").status_code == 409
