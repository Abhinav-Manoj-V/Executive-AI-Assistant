import json
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.capability_models import CapabilityGrant
from app.integration_models import ProviderConnection
from app.integration_providers import CALENDAR, GMAIL, Providers
from app.knowledge_models import KnowledgeDocument
from app.main import create_app
from app.meeting_models import Meeting, MeetingSource
from app.models import AuditEvent, WorkspaceMembership
from app.provision import provision_member
from app.settings import Settings
from app.workflow_models import WorkflowRun, WorkflowTick
from app.workflow_service import WorkflowProcessor

BASE = "/api/v1/workflows"


def checked(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


@pytest.mark.skipif(
    os.environ.get("VERIFY_WORKFLOWS") != "1", reason="Requires the disposable verifier."
)
def test_connected_workflow_schedule_assistant_approval_and_recovery(monkeypatch):
    from app import workflow_api

    # Build Settings with the same key as the fixture grants.
    key = Fernet.generate_key()
    cipher = Fernet(key)
    settings = Settings(
        workflow_provider="google",
        google_client_id="synthetic",
        google_client_secret="synthetic",
        integration_token_key=key.decode(),
        assistant_provider="mock",
    )
    assert settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    origin = {"Origin": settings.frontend_origin}
    now = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0)
    calls, outgoing = [], []
    failure = None

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz else now.replace(tzinfo=None)

    monkeypatch.setattr(workflow_api, "datetime", Clock)

    def upstream(request):
        nonlocal failure
        path = request.url.path
        calls.append(path)
        if path == "/token":
            if failure == "expired":
                return httpx.Response(400)
            return httpx.Response(
                200, json={"access_token": "refreshed", "token_type": "Bearer", "expires_in": 3600}
            )
        assert request.headers["authorization"] in {"Bearer refreshed", "Bearer fixture"}
        if "/calendar/v3/" in path:
            if failure == "offline":
                raise httpx.ConnectError("fixture connection failure", request=request)
            if failure == "unauthorized":
                failure = None
                return httpx.Response(401)
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "connected-event",
                            "summary": "Connected board meeting",
                            "start": {"dateTime": (now + timedelta(minutes=45)).isoformat()},
                            "end": {"dateTime": (now + timedelta(minutes=70)).isoformat()},
                        }
                    ]
                },
            )
        if path.endswith("/messages/send"):
            outgoing.append(path)
            return httpx.Response(200, json={"id": "synthetic-delivery"})
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "mail-1"}]})
        if path.endswith("/mail-1"):
            return httpx.Response(
                200,
                json={
                    "payload": {
                        "headers": [
                            {"name": "Subject", "value": "Connected board agenda"},
                            {"name": "From", "value": "sender@example.test"},
                        ]
                    }
                },
            )
        pytest.fail(f"Unexpected provider route {path}")

    transport = httpx.MockTransport(upstream)
    processor = WorkflowProcessor(
        engine,
        SimpleNamespace(ask=lambda *_: SimpleNamespace(citations=[])),
        Providers(settings, transport),
    )
    tag = uuid4().hex[:8]
    password = "phase9h-fixture-password"
    emails = [f"live-{tag}@example.test", f"peer-{tag}@example.test"]
    with Session(engine) as db:
        workspace, peer_workspace = [
            provision_member(
                db,
                email=email,
                full_name="Executive Fixture",
                slug=f"phase9h-{index}-{tag}",
                workspace_name="Phase 9H Fixture",
                role="executive",
                password=password,
            )
            for index, email in enumerate(emails)
        ]
        user = db.scalar(
            select(WorkspaceMembership.user_id).where(WorkspaceMembership.workspace_id == workspace)
        )
        other = db.scalar(
            select(WorkspaceMembership.user_id).where(
                WorkspaceMembership.workspace_id == peer_workspace
            )
        )
        for application, scopes in (("gmail", list(GMAIL)), ("google_calendar", [CALENDAR])):
            db.add(
                ProviderConnection(
                    workspace_id=workspace,
                    owner_id=user,
                    provider="google",
                    application=application,
                    subject="fixture",
                    label="demo@example.test",
                    scopes=scopes,
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                    encrypted_token=cipher.encrypt(
                        json.dumps({"access": "fixture", "refresh": "fixture"}).encode()
                    ).decode(),
                )
            )
        meeting = Meeting(
            workspace_id=workspace,
            owner_id=user,
            title="Connected board follow-up",
            held_at=now - timedelta(hours=4),
            attendees=[],
            visibility="private",
            revision=1,
        )
        db.add(meeting)
        db.flush()
        db.add(
            MeetingSource(
                meeting_id=meeting.id,
                kind="transcript",
                content_type="text/plain",
                digest="a" * 64,
                byte_count=40,
                uploaded_by=user,
                state="ready",
                attempts=1,
                lines=[{"text": "Decision: Follow up with the board.", "start": None, "end": None}],
                summary={"decisions": [1]},
            )
        )
        db.commit()

    def queue_ticks(at, *kinds):
        with Session(engine) as db:
            for kind in kinds:
                processor.schedule(db, WorkflowTick(kind=kind, bucket=at), at)
            db.commit()

    app = create_app(settings, provider_transport=transport)
    with TestClient(app) as client, TestClient(app) as peer:
        for browser, email in zip((client, peer), emails, strict=True):
            assert (
                browser.post(
                    "/api/v1/auth/login",
                    headers=origin,
                    json={"email": email, "password": password},
                ).status_code
                == 204
            )
        queue_ticks(now, "daily", "prep", "post", "reminders")
        queue_ticks(now, "daily", "prep", "post", "reminders")
        failure = "unauthorized"
        processor.pending(now)
        runs = {row["kind"]: row for row in checked(client.get(BASE))}
        assert set(runs) == {"daily", "prep", "post", "reminders"}
        assert all(row["provider"] == "google" and row["trigger"] == "n8n" for row in runs.values())
        assert checked(peer.get(BASE)) == []
        assert peer.get(f"{BASE}/{runs['daily']['id']}").status_code == 404
        peer_chat = checked(peer.post("/api/v1/assistant/conversations", headers=origin), 201)
        blocked = checked(
            peer.post(
                f"/api/v1/assistant/conversations/{peer_chat['id']}/messages",
                headers=origin,
                json={
                    "content": "Show today’s executive briefing",
                    "provider": "google",
                    "request_id": str(uuid4()),
                },
            )
        )
        assert "Connect the required application" in blocked["messages"][-1]["content"]
        with Session(engine) as db:
            assert (
                db.scalar(
                    select(AuditEvent.status).where(
                        AuditEvent.workspace_id == peer_workspace,
                        AuditEvent.action == "assistant_briefing_requested",
                    )
                )
                == "failed"
            )
        assert "Connected board agenda" in json.dumps(
            checked(client.get(f"{BASE}/{runs['daily']['id']}"))
        )
        assert "Connected board meeting" in json.dumps(
            checked(client.get(f"{BASE}/{runs['prep']['id']}"))
        )
        assert calls.count("/token") == 1
        assert checked(client.get(f"{BASE}/{runs['reminders']['id']}"))["result"]["delivered"] == 1

        with Session(engine) as db:
            followup = db.get(WorkflowRun, UUID(runs["post"]["id"]))
            document = db.get(KnowledgeDocument, UUID(followup.result["knowledge_id"]))
            document.state = "ready"
            db.commit()
        processor.pending(now + timedelta(seconds=30))

        def approval():
            data = {
                "recipient": "recipient@example.test",
                "subject": "Reviewed follow-up",
                "body": "Synthetic follow-up.",
            }
            return checked(
                client.post(
                    f"{BASE}/{runs['post']['id']}/draft-approval", headers=origin, json=data
                ),
                202,
            )

        draft = approval()
        assert draft["id"] == approval()["id"]
        assert outgoing == []
        url = f"/api/v1/integrations/approvals/{draft['id']}/decision"
        decision = {"decision": "approve", "fingerprint": draft["fingerprint"]}
        assert peer.post(url, headers=origin, json=decision).status_code == 404
        assert checked(client.post(url, headers=origin, json=decision))["status"] == "sent"
        assert checked(client.post(url, headers=origin, json=decision))["status"] == "sent"
        assert len(outgoing) == 1

        chat = checked(client.post("/api/v1/assistant/conversations", headers=origin), 201)
        answer = checked(
            client.post(
                f"/api/v1/assistant/conversations/{chat['id']}/messages",
                headers=origin,
                json={"content": "Show inbox", "provider": "google", "request_id": str(uuid4())},
            )
        )
        assert "Gmail returned 1" in answer["messages"][-1]["content"]
        assert "Connected board agenda" not in json.dumps(answer)

        at = now + timedelta(minutes=16)
        queue_ticks(at, "reminders")
        failure = "offline"
        processor.pending(at)
        failed = next(row for row in checked(client.get(BASE)) if row["status"] == "failed")
        assert "could not be reached" in failed["error"]
        failure = None
        checked(client.post(f"{BASE}/{failed['id']}/retry", headers=origin), 202)
        processor.pending(at)
        assert checked(client.get(f"{BASE}/{failed['id']}"))["result"]["delivered"] == 0

        with Session(engine) as db:
            revoked = db.get(CapabilityGrant, (workspace, "gmail_read"))
            revoked.status = "revoked"
            revoked.version += 1
            db.commit()
        assert client.get(f"{BASE}/{runs['daily']['id']}").status_code == 403
        with Session(engine) as db:
            calendar_grant = db.scalar(
                select(ProviderConnection).where(
                    ProviderConnection.workspace_id == workspace,
                    ProviderConnection.application == "google_calendar",
                )
            )
            calendar_grant.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
        at += timedelta(minutes=15)
        queue_ticks(at, "reminders")
        with Session(engine) as db:
            calendar_read = db.get(CapabilityGrant, (workspace, "google_calendar_read"))
            calendar_read.status = "revoked"
            calendar_read.version += 1
            db.commit()
        provider_calls = len(calls)
        processor.pending(at)
        assert len(calls) == provider_calls
        with Session(engine) as db:
            calendar_read = db.get(CapabilityGrant, (workspace, "google_calendar_read"))
            calendar_read.status = "granted"
            calendar_read.version += 1
            db.commit()
        failure = "expired"
        at += timedelta(minutes=15)
        queue_ticks(at, "reminders")
        processor.pending(at)
        assert any(
            "expired or was revoked" in (run["error"] or "") for run in checked(client.get(BASE))
        )
        checked(
            client.post(
                "/api/v1/applications/google_calendar/disconnect",
                headers=origin,
                json={"workspace_id": str(workspace)},
            )
        )
        assert client.get(f"{BASE}/{runs['reminders']['id']}").status_code == 409
        assert len(outgoing) == 1

        with Session(engine) as db:
            recorded = list(
                db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == workspace))
            )
            assert any(
                row.action == "email_retrieved" and row.mode == "mock" and row.workflow_id
                for row in recorded
            )
            assert any(
                row.action == "workflow_executed" and row.status == "failed" for row in recorded
            )
            assert any(
                row.action == "workflow_executed" and row.status == "denied" for row in recorded
            )
            assert not db.scalar(select(WorkflowRun.id).where(WorkflowRun.owner_id == other))
    engine.dispose()
