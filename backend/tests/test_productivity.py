import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.main import create_app
from app.provision import provision_member
from app.settings import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="The localhost verifier runs these cases in a disposable PostgreSQL database.",
)

P = "/api/v1/productivity"
A = "/api/v1/assistant/conversations"
PASSWORD = "productivity-fixture-password-only"


@pytest.fixture
def account():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    tag = uuid4().hex[:10]
    emails = [f"productivity-{kind}-{tag}@example.test" for kind in ("first", "other")]
    with Session(engine) as db:
        for email in emails:
            provision_member(
                db,
                email=email,
                full_name="Fixture",
                slug=f"productivity-{tag}",
                workspace_name="Productivity",
                role="executive",
                password=PASSWORD,
            )
        db.commit()
    try:
        with TestClient(create_app(settings)) as client:
            client.headers["Origin"] = settings.frontend_origin
            sign_in(client, emails[0])
            yield client, emails[1]
    finally:
        engine.dispose()


def sign_in(client, email):
    result = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert result.status_code == 204


def proposal(client, action):
    response = client.post(P + "/approvals", json=action)
    assert response.status_code == 201, response.text
    return response.json()


def decide(client, key, decision="approve"):
    return client.post(f"{P}/approvals/{key}/decision", json={"decision": decision})


def test_mock_mail_draft_edition_thread_and_account_isolation(account):
    client, other = account
    assert client.post(P + "/demo").json() == {"loaded": True}
    assert client.post(P + "/demo").json() == {"loaded": False}
    mail = client.get(P + "/mail", params={"query": "project review", "important": True}).json()
    assert len(mail) == 1
    message_id = mail[0]["id"]
    detail = client.get(f"{P}/mail/{message_id}").json()
    assert len(detail["thread"]) == 2 and "agenda" in detail["summary"]
    draft = {
        "action": "send_email",
        "recipient": detail["sender"],
        "subject": "Re: Project review agenda",
        "body": "Original draft.",
        "reply_to_id": message_id,
    }
    review = proposal(client, draft)
    assert client.get(P + "/mail", params={"folder": "sent"}).json() == []
    revised = client.post(
        f"{P}/approvals/{review['id']}/edit", json={**draft, "body": "Exact reviewed draft."}
    ).json()
    assert revised["supersedes_id"] == review["id"]
    assert decide(client, review["id"]).status_code == 409
    outcome = decide(client, revised["id"])
    assert outcome.status_code == 200
    assert decide(client, revised["id"]).json() == outcome.json()
    sent = client.get(P + "/mail", params={"folder": "sent"}).json()
    assert len(sent) == 1
    assert client.get(f"{P}/mail/{sent[0]['id']}").json()["body"] == "Exact reviewed draft."
    assert len(client.get(f"{P}/mail/{message_id}").json()["thread"]) == 3
    rejected = proposal(client, draft)
    assert decide(client, rejected["id"], "reject").json()["status"] == "rejected"
    assert len(client.get(P + "/mail", params={"folder": "sent"}).json()) == 1

    sign_in(client, other)
    assert client.get(P + "/mail").json() == []
    assert client.get(f"{P}/mail/{message_id}").status_code == 404
    assert client.get(P + "/approvals").json() == []
    assert decide(client, revised["id"]).status_code == 404


def test_calendar_rechecks_conflicts_and_updates_and_cancels_reviewed_versions(account):
    client, _ = account
    action = {
        "action": "create_event",
        "title": "Mock planning meeting",
        "starts_at": "2030-04-01T10:00",
        "ends_at": "2030-04-01T10:30",
        "attendees": ["fixture@example.test"],
        "all_day": False,
    }
    first = proposal(client, action)
    second = proposal(client, {**action, "title": "Overlapping plan"})
    assert client.get(P + "/events", params={"day": "2030-04-01"}).json() == []
    assert decide(client, first["id"]).json()["status"] == "approved"
    assert decide(client, second["id"]).status_code == 409
    slot = client.get(
        P + "/availability", params={"starts_at": action["starts_at"], "ends_at": action["ends_at"]}
    ).json()
    assert (
        len(slot["conflicts"]) == 1
        and slot["suggestions"][0]["starts_at"] > slot["conflicts"][0]["starts_at"]
    )
    events = client.get(P + "/events", params={"day": "2030-04-01", "days": 7}).json()
    event = events[0]
    assert event["starts_at"] == "2030-04-01T04:30:00Z"
    update = proposal(
        client,
        {
            **action,
            "action": "update_event",
            "event_id": event["id"],
            "revision": event["revision"],
            "title": "Updated planning meeting",
            "attendees": ["new@example.test"],
        },
    )
    assert decide(client, update["id"]).json()["status"] == "approved"
    event = client.get(P + "/events", params={"day": "2030-04-01"}).json()[0]
    assert event["title"] == "Updated planning meeting" and event["attendees"] == [
        "new@example.test"
    ]
    plan = {"action": "cancel_event", "event_id": event["id"], "revision": event["revision"]}
    rejected = proposal(client, plan)
    assert decide(client, rejected["id"], "reject").json()["status"] == "rejected"
    assert len(client.get(P + "/events", params={"day": "2030-04-01"}).json()) == 1
    assert decide(client, proposal(client, plan)["id"]).json()["status"] == "approved"
    all_day = proposal(
        client,
        {
            **action,
            "title": "Research day",
            "all_day": True,
            "starts_at": "2030-04-01T00:00",
            "ends_at": "2030-04-02T00:00",
        },
    )
    assert decide(client, all_day["id"]).json()["status"] == "approved"
    assert client.get(P + "/events", params={"day": "2030-04-01"}).json()[0]["all_day"]


def test_tasks_reminders_due_and_approval_gated_deletion(account):
    client, _ = account
    past = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    task = client.post(
        P + "/tasks",
        json={
            "title": "Review the local release",
            "priority": "high",
            "due_at": past,
        },
    ).json()
    reminder = client.post(
        P + "/reminders",
        json={
            "title": "Review reminder",
            "due_at": past,
            "task_id": task["id"],
        },
    ).json()
    status = client.get(P + "/status").json()
    assert status["overdue_tasks"] == 1 and status["due_reminders"] == 1
    updated = client.post(
        f"{P}/tasks/{task['id']}",
        json={
            "title": task["title"],
            "priority": "high",
            "due_at": past,
            "revision": task["revision"],
            "status": "completed",
        },
    ).json()
    assert updated["status"] == "completed"
    assert client.post(
        f"{P}/reminders/{reminder['id']}",
        json={
            "title": reminder["title"],
            "task_id": task["id"],
            "due_at": past,
            "dismissed": True,
        },
    ).json()["dismissed"]
    assert client.get(P + "/status").json()["due_reminders"] == 0
    action = {"action": "delete_task", "task_id": task["id"], "revision": updated["revision"]}
    review = proposal(client, action)
    assert review["proposal"]["reminder_count"] == 1
    assert len(client.get(P + "/tasks").json()) == 1
    assert decide(client, review["id"], "reject").json()["status"] == "rejected"
    assert len(client.get(P + "/reminders").json()) == 1
    assert decide(client, proposal(client, action)["id"]).json()["status"] == "approved"
    assert client.get(P + "/tasks").json() == []
    assert client.get(P + "/reminders").json() == []


def test_langgraph_drafts_and_schedules_using_same_mock_approval_service(account):
    client, _ = account
    client.post(P + "/demo")
    thread = client.post(A).json()["id"]

    def ask(content):
        result = client.post(
            f"{A}/{thread}/messages",
            json={
                "content": content,
                "request_id": str(uuid4()),
            },
        )
        assert result.status_code == 200, result.text
        return result.json()

    draft = ask("Draft a professional reply to the latest email about the project review.")
    assert draft["approvals"][0]["proposal"]["recipient"] == "maya@example.test"
    assert client.get(P + "/mail", params={"folder": "sent"}).json() == []
    booking = ask("Schedule a project review meeting tomorrow at 10 AM.")
    action = next(row for row in booking["approvals"] if row["action"] == "create_event")
    approved = client.post(
        f"{A}/{thread}/approvals/{action['id']}/decision", json={"decision": "approve"}
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert "Task saved" in ask("Create task Prepare project slides")["messages"][-1]["content"]
    assert (
        "Reminder saved"
        in ask("Remind me to check slides tomorrow at 9 AM")["messages"][-1]["content"]
    )
