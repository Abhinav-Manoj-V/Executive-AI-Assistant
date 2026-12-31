import json
import os
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.knowledge_index import KnowledgeError
from app.knowledge_service import KnowledgeProcessor, KnowledgeService
from app.main import create_app
from app.meeting_processing import MeetingProcessor
from app.models import WorkspaceMembership
from app.productivity_models import CalendarEvent, MockMail, Reminder, Task
from app.provision import provision_member
from app.settings import PROJECT_ROOT, Settings
from app.workflow_context import interval
from app.workflow_models import WorkflowRun, WorkflowTick
from app.workflow_service import WorkflowProcessor, minute

ROOT = "/api/v1/workflows"


def test_n8n_definitions_schedule_only_allowlisted_ticks():
    definitions = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (PROJECT_ROOT / "infrastructure" / "n8n" / "workflows").glob("*.json")
    ]
    assert len({item["id"] for item in definitions}) == 4
    commands = set()
    for item in definitions:
        assert item["settings"]["saveDataSuccessExecution"] == "none"
        assert item["settings"]["saveManualExecutions"] is False
        actual = {node["type"]: node for node in item["nodes"]}
        assert set(actual) == {
            "n8n-nodes-base.manualTrigger",
            "n8n-nodes-base.scheduleTrigger",
            "n8n-nodes-base.postgres",
        }
        node = actual["n8n-nodes-base.postgres"]
        assert node["credentials"]["postgres"]["id"] == "ExecP8QueueCred1"
        commands.add(node["parameters"]["query"])
    assert commands == {
        f"SELECT public.enqueue_workflow_tick('{kind}') AS queued;"
        for kind in (
            "daily",
            "prep",
            "post",
            "reminders",
        )
    }


def test_day_bounds_follow_the_executive_timezone():
    start, end = interval(date(2026, 3, 8), "America/New_York")
    assert start == datetime(2026, 3, 8, 5, tzinfo=UTC)
    assert end - start == timedelta(hours=23)


def receipt(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


@pytest.mark.skipif(
    os.environ.get("VERIFY_WORKFLOWS") != "1", reason="Use the disposable workflow verifier."
)
def test_workflow_ticks_briefings_resume_reminders_and_approval(tmp_path, monkeypatch):
    from app import assistant_api, workflow_api

    settings = Settings(meeting_storage_dir=tmp_path)
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    assert settings.knowledge_collection.startswith("phase2_test_")
    engine = create_engine(str(settings.database_url))
    knowledge = KnowledgeService(settings)
    workflows = WorkflowProcessor(engine, knowledge)
    meetings = MeetingProcessor(engine, settings)
    index = KnowledgeProcessor(engine, knowledge)
    tag = uuid4().hex[:8]
    owner, peer = f"workflow-{tag}@example.test", f"workflow-peer-{tag}@example.test"
    password = "workflow-fixture-password"
    origin = {"Origin": settings.frontend_origin}
    now = datetime.now(UTC).replace(hour=9, minute=30, second=0, microsecond=0)
    reminder_time = max(datetime.now(UTC), now) + timedelta(days=1)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz else now.replace(tzinfo=None)

    monkeypatch.setattr(workflow_api, "datetime", Clock)
    monkeypatch.setattr(assistant_api, "datetime", Clock)

    def added_ticks(*kinds, when=now):
        with Session(engine) as db:
            for kind in kinds:
                db.add(WorkflowTick(kind=kind, bucket=minute(when)))
            db.commit()

    def drain(at):
        # The full regression run also has other test memberships. Drain bounded worker batches
        # until this clock's ready jobs are consumed.
        for _ in range(10):
            workflows.pending(at)
            with Session(engine) as db:
                due = db.scalar(
                    select(func.count())
                    .select_from(WorkflowRun)
                    .where(
                        WorkflowRun.status.in_(
                            ("queued", "waiting_review", "waiting_source", "waiting_index")
                        ),
                        WorkflowRun.next_at <= at,
                    )
                )
            if due == 0:
                return
        pytest.fail("The workflow worker did not drain its ready batches.")

    def counts(model, uid):
        with Session(engine) as db:
            return db.scalar(select(func.count()).select_from(model).where(model.owner_id == uid))

    def rows(client):
        return receipt(client.get(ROOT))

    def run_detail(client, key):
        return receipt(client.get(ROOT + "/" + key))

    try:
        with Session(engine) as db:
            assert db.scalar(text("SELECT public.enqueue_workflow_tick('daily')"))
            assert not db.scalar(text("SELECT public.enqueue_workflow_tick('daily')"))
            db.rollback()
            workspace = provision_member(
                db,
                email=owner,
                full_name="Workflow Owner",
                slug=f"workflow-{tag}",
                workspace_name="Workflow",
                role="executive",
                password=password,
            )
            provision_member(
                db,
                email=peer,
                full_name="Workflow Peer",
                slug=f"workflow-{tag}",
                workspace_name=None,
                role="administrator",
                password=password,
            )
            user = db.scalar(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace,
                    WorkspaceMembership.role == "executive",
                )
            ).user_id
            model_scope = {"workspace_id": workspace, "owner_id": user}
            event_key = uuid4()
            done_key = uuid4()
            db.add_all(
                [
                    CalendarEvent(
                        id=event_key,
                        **model_scope,
                        title="Orchid equipment review",
                        starts_at=now + timedelta(minutes=40),
                        ends_at=now + timedelta(minutes=70),
                        attendees=["supplier@example.test"],
                        all_day=False,
                        cancelled=False,
                        revision=1,
                    ),
                    MockMail(
                        **model_scope,
                        thread_id=uuid4(),
                        direction="inbox",
                        sender="supplier@example.test",
                        recipient=owner,
                        subject="Orchid equipment quote",
                        body="Orchid equipment quote.",
                        important=True,
                    ),
                    Task(
                        **model_scope,
                        title="Overdue Orchid checklist",
                        priority="high",
                        status="pending",
                        due_at=now - timedelta(hours=1),
                        revision=1,
                    ),
                    Task(
                        id=done_key,
                        **model_scope,
                        title="Completed task",
                        priority="normal",
                        status="completed",
                        due_at=now - timedelta(hours=1),
                        revision=1,
                    ),
                ]
            )
            db.flush()
            db.add_all(
                [
                    Task(
                        **model_scope,
                        title="Orchid deadline",
                        priority="normal",
                        status="pending",
                        due_at=now + timedelta(days=2),
                        revision=1,
                    ),
                    Reminder(
                        **model_scope,
                        title="Due Orchid reminder",
                        due_at=now - timedelta(minutes=5),
                        dismissed=False,
                    ),
                    Reminder(
                        **model_scope,
                        title="Suppressed completed reminder",
                        due_at=now - timedelta(minutes=5),
                        task_id=done_key,
                        dismissed=False,
                    ),
                ]
            )
            db.commit()

        app = create_app(settings)
        with TestClient(app) as client, TestClient(app) as other:
            assert client.get(ROOT).status_code == 401
            for browser, email in [(client, owner), (other, peer)]:
                assert (
                    browser.post(
                        "/api/v1/auth/login",
                        json={"email": email, "password": password},
                        headers=origin,
                    ).status_code
                    == 204
                )
            previous = receipt(
                client.post(
                    "/api/v1/meetings",
                    json={
                        "title": "Orchid equipment decisions",
                        "held_at": (now - timedelta(days=1)).isoformat(),
                        "attendees": ["supplier@example.test"],
                    },
                    headers=origin,
                ),
                201,
            )
            meeting_url = "/api/v1/meetings/" + previous["id"]
            source = receipt(
                client.post(
                    meeting_url + "/sources?kind=transcript",
                    headers={
                        **origin,
                        "Content-Type": "text/plain",
                    },
                    content=(
                        b"Decision: Approve the Orchid equipment quote.\n"
                        b"Question: Is the warranty included?\n"
                        b"Action: Send the Orchid purchase list.\n"
                    ),
                ),
                202,
            )
            assert (
                other.post(
                    ROOT + "/run",
                    json={
                        "kind": "post",
                        "target_id": source["id"],
                    },
                    headers=origin,
                ).status_code
                == 404
            )
            assert (
                other.post(
                    ROOT + "/run",
                    json={
                        "kind": "prep",
                        "target_id": str(event_key),
                    },
                    headers=origin,
                ).status_code
                == 404
            )
            manual = receipt(
                client.post(ROOT + "/run", json={"kind": "daily"}, headers=origin), 202
            )
            assert client.post(ROOT + "/run", json={"kind": "daily"}).status_code == 403
            assert (
                receipt(client.post(ROOT + "/run", json={"kind": "daily"}, headers=origin), 202)[
                    "id"
                ]
                == manual["id"]
            )

            doc = receipt(
                client.post(
                    "/api/v1/documents/upload",
                    params={
                        "kind": "text",
                        "name": "Orchid equipment.txt",
                    },
                    headers={**origin, "Content-Type": "text/plain"},
                    content=b"Orchid equipment review approved the equipment purchase.",
                ),
                202,
            )
            index.pending()
            assert receipt(client.get("/api/v1/documents"))[0]["id"] == doc["id"]

            # Skip the first preparation attempt to verify observable failure and a retry.
            with monkeypatch.context() as patch:

                def unavailable(*_args):
                    raise KnowledgeError("Qdrant is unavailable.", 503)

                patch.setattr(knowledge, "ask", unavailable)
                added_ticks("daily", "prep", "post", "reminders")
                drain(now)

            runs = rows(client)
            assert len(runs) == 4
            by_kind = {run["kind"]: run for run in runs}
            assert by_kind["prep"]["trigger"] == "n8n" and by_kind["prep"]["status"] == "failed"
            assert by_kind["prep"]["attempts"] == 1
            assert by_kind["post"]["status"] == "waiting_source"
            assert by_kind["daily"]["id"] == manual["id"]
            daily = run_detail(client, manual["id"])
            daily_text = json.dumps(daily["result"])
            assert all(
                title in daily_text
                for title in (
                    "Orchid equipment review",
                    "Orchid equipment quote",
                    "Overdue Orchid checklist",
                    "Orchid deadline",
                    "Due Orchid reminder",
                )
            )
            chat = receipt(client.post("/api/v1/assistant/conversations", headers=origin), 201)
            answer = receipt(
                client.post(
                    f"/api/v1/assistant/conversations/{chat['id']}/messages",
                    json={"content": "Show today’s executive briefing", "request_id": str(uuid4())},
                    headers=origin,
                )
            )
            assert "Overdue Orchid checklist" in answer["messages"][-1]["content"]
            assert other.get(ROOT + "/" + manual["id"]).status_code == 404
            assert receipt(other.get(ROOT + "/notifications")) == []
            notices = receipt(client.get(ROOT + "/notifications"))
            assert {item["kind"] for item in notices} == {"reminder", "overdue", "upcoming"}
            assert (
                other.post(
                    ROOT + f"/notifications/{notices[0]['id']}/read", headers=origin
                ).status_code
                == 404
            )
            assert (
                client.post(
                    ROOT + f"/notifications/{notices[0]['id']}/read", headers=origin
                ).status_code
                == 200
            )

            prep_id = by_kind["prep"]["id"]
            post_id = by_kind["post"]["id"]
            receipt(client.post(ROOT + f"/{prep_id}/retry", headers=origin), 202)
            meetings.pending()
            drain(now + timedelta(seconds=16))
            prep = run_detail(client, prep_id)
            assert prep["status"] == "completed" and prep["attempts"] == 2
            assert any("Orchid equipment.txt" == item["title"] for item in prep["citations"])
            assert "Is the warranty included?" in json.dumps(prep["result"])
            assert "Approve the Orchid equipment quote" in json.dumps(prep["result"])
            assert run_detail(client, post_id)["status"] == "waiting_review"
            assert counts(Task, user) == 3 and counts(MockMail, user) == 1

            action = receipt(client.get(meeting_url))["sources"][0]["actions"][0]
            approved = receipt(
                client.post(
                    meeting_url + f"/actions/{action['id']}",
                    json={
                        "decision": "approve",
                        "title": "Send approved purchase list",
                        "due_at": (reminder_time + timedelta(hours=1)).isoformat(),
                        "remind_at": reminder_time.isoformat(),
                    },
                    headers=origin,
                )
            )
            assert approved["task_id"] and approved["reminder_id"]
            drain(now + timedelta(seconds=32))
            staged = run_detail(client, post_id)
            assert staged["status"] == "waiting_index" and staged["result"]["approved"] == 1
            assert "Send approved purchase list" in staged["result"]["draft"]["body"]
            removed = staged["result"]["knowledge_id"]
            removal = receipt(
                client.post(
                    f"/api/v1/documents/{removed}/delete", json={"revision": 1}, headers=origin
                ),
                202,
            )
            receipt(
                client.post(
                    f"/api/v1/productivity/approvals/{removal['id']}/decision",
                    json={"decision": "approve"},
                    headers=origin,
                ),
                200,
            )
            drain(now + timedelta(seconds=48))
            assert run_detail(client, post_id)["status"] == "failed"
            imported = receipt(
                client.post(
                    "/api/v1/documents/import",
                    headers=origin,
                    json={
                        "kind": "meeting_summary",
                        "source_id": source["id"],
                        "visibility": "private",
                    },
                ),
                202,
            )
            receipt(client.post(ROOT + f"/{post_id}/retry", headers=origin), 202)
            index.pending()
            # A new processor resumes the persisted checkpoint and preserves the draft.
            WorkflowProcessor(engine, knowledge).pending(now + timedelta(seconds=49))
            finalized = run_detail(client, post_id)
            assert (
                finalized["status"] == "completed"
                and finalized["result"]["knowledge_id"] == imported["id"]
            )
            assert finalized["result"]["draft"] == staged["result"]["draft"]
            assert counts(MockMail, user) == 1
            draft = {**finalized["result"]["draft"], "recipient": "supplier@example.test"}
            preview = receipt(
                client.post(ROOT + f"/{post_id}/draft-approval", json=draft, headers=origin), 202
            )
            assert preview["status"] == "pending"
            assert (
                receipt(
                    client.post(ROOT + f"/{post_id}/draft-approval", json=draft, headers=origin),
                    202,
                )["id"]
                == preview["id"]
            )
            assert counts(MockMail, user) == 1
            approved_mail = receipt(
                client.post(
                    f"/api/v1/productivity/approvals/{preview['id']}/decision",
                    json={"decision": "approve"},
                    headers=origin,
                )
            )
            assert approved_mail["status"] == "approved" and counts(MockMail, user) == 2

            added_ticks("daily", "prep", "post", "reminders", when=now + timedelta(minutes=1))
            drain(now + timedelta(minutes=1))
            assert len(rows(client)) == 4
            assert len(receipt(client.get(ROOT + "/notifications"))) == 4
            with Session(engine) as db:
                assert db.get(WorkflowRun, UUID(post_id)).approval_id == UUID(preview["id"])
    finally:
        engine.dispose()
