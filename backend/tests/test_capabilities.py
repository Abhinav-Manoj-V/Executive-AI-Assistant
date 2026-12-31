import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models import ActionApproval, AuditEvent, Workspace
from app.productivity_models import MockMail
from app.provision import provision_member
from app.settings import Settings
from app.workflow_models import WorkflowRun, WorkflowTick
from app.workflow_service import WorkflowProcessor
from tests.test_accounts import API, client_for, login, register, signup_form

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1", reason="Use disposable PostgreSQL."
)

PRODUCTIVITY = API + "/productivity"
PERMISSIONS = API + "/permissions"
CENTRE = API + "/approval-centre"
DRAFT = {
    "action": "send_email",
    "recipient": "recipient@example.test",
    "subject": "Original",
    "body": "Reviewed body",
}


@pytest.fixture
def environment():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url), hide_parameters=True)
    try:
        yield settings, engine
    finally:
        engine.dispose()


def choose(client, key, decision="grant"):
    result = client.post(f"{PERMISSIONS}/{key}", json={"decision": decision})
    assert result.status_code == 200, result.text
    return result.json()


def propose(client, **changes):
    response = client.post(f"{PRODUCTIVITY}/approvals", json={**DRAFT, **changes})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def decide(client, key, decision="approve"):
    return client.post(f"{PRODUCTIVITY}/approvals/{key}/decision", json={"decision": decision})


def test_default_deny_request_history_and_admin_isolation(environment):
    settings, engine = environment
    with client_for(settings) as owner, client_for(settings) as admin:
        profile, _ = register(owner, signup_form())
        workspace_id = UUID(profile["active_workspace"]["id"])
        assert owner.post(f"{PRODUCTIVITY}/approvals", json=DRAFT).status_code == 403
        assert owner.post(f"{PRODUCTIVITY}/approvals", json=DRAFT).status_code == 403
        requests = owner.get(PERMISSIONS).json()["requests"]
        assert len(requests) == 1 and requests[0]["capability"] == "mail_send"
        assert requests[0]["status"] == "pending"
        choose(owner, "mail_send", "deny")
        assert owner.post(f"{PRODUCTIVITY}/approvals", json=DRAFT).status_code == 403
        assert {row["status"] for row in owner.get(PERMISSIONS).json()["requests"]} == {
            "pending",
            "denied",
        }
        choose(owner, "mail_send")
        pending = propose(owner)
        form = signup_form()
        with Session(engine) as db:
            slug = db.get(Workspace, workspace_id).slug
            provision_member(
                db,
                email=form["email"].lower(),
                full_name="Audit Administrator",
                slug=slug,
                workspace_name=None,
                role="administrator",
                password=form["password"],
            )
            db.commit()
        assert login(admin, form["email"], form["password"]).status_code == 204
        assert admin.post(PERMISSIONS + "/mail_read", json={"decision": "grant"}).status_code == 403
        assert admin.get(CENTRE).json()["actions"] == []
        assert decide(admin, pending).status_code == 404
        assert admin.post(f"{PRODUCTIVITY}/approvals", json=DRAFT).status_code == 403
        assert (
            admin.post(
                API + "/workspace/policy", json={"meeting_visibility": "workspace"}
            ).status_code
            == 204
        )


def test_revoke_stale_edit_expiry_and_concurrent_receipt(environment):
    settings, engine = environment
    with client_for(settings) as owner:
        profile, _ = register(owner, signup_form())
        scope = UUID(profile["active_workspace"]["id"])
        choose(owner, "mail_send")
        stale = propose(owner)
        choose(owner, "mail_send", "revoke")
        assert decide(owner, stale).status_code == 403
        assert owner.get(CENTRE).json()["actions"][0]["status"] == "failed"
        choose(owner, "mail_send")
        before_regrant = propose(owner)
        choose(owner, "mail_send", "revoke")
        choose(owner, "mail_send")
        assert decide(owner, before_regrant).status_code == 409
        expired = propose(owner)
        with Session(engine) as db:
            db.get(ActionApproval, UUID(expired)).created_at = datetime.now(UTC) - timedelta(days=2)
            db.commit()
        assert decide(owner, expired).status_code == 409

        original = propose(owner)
        result = owner.post(
            f"{PRODUCTIVITY}/approvals/{original}/edit",
            json={**DRAFT, "subject": "Edited exact version"},
        )
        assert result.status_code == 200, result.text
        replacement = result.json()["id"]
        assert decide(owner, original).status_code == 409

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: decide(owner, replacement), range(2)))
        assert all(item.status_code == 200 and item.json() == results[0].json() for item in results)
        with Session(engine) as db:
            messages = db.scalars(
                select(MockMail).where(MockMail.workspace_id == scope, MockMail.direction == "sent")
            ).all()
            assert [message.subject for message in messages] == ["Edited exact version"]
        states = {card["id"]: card for card in owner.get(CENTRE).json()["actions"]}
        assert states[replacement]["status"] == "executed" and states[replacement]["receipt"]
        assert states[expired]["status"] == "expired"
        assert states[original]["status"] == "superseded"


def test_assistant_and_n8n_cannot_bypass_revocation(environment):
    settings, engine = environment
    with client_for(settings) as owner:
        profile, _ = register(owner, signup_form())
        workspace = UUID(profile["active_workspace"]["id"])
        conversation = owner.post(API + "/assistant/conversations", json={}).json()["id"]
        assistant = f"{API}/assistant/conversations/{conversation}/messages"
        response = owner.post(
            assistant, json={"request_id": str(uuid4()), "content": "Create task Private task"}
        )
        assert response.status_code == 200
        assert "Permission required" in response.json()["messages"][-1]["content"]
        assert owner.get(f"{PRODUCTIVITY}/tasks").status_code == 403
        choose(owner, "tasks")
        assert owner.get(f"{PRODUCTIVITY}/tasks").json() == []
        assert owner.post(API + "/workflows/run", json={"kind": "reminders"}).status_code == 403

        for key in ("automation", "tasks", "calendar_read"):
            choose(owner, key)
        queued = owner.post(API + "/workflows/run", json={"kind": "reminders"})
        assert queued.status_code == 202, queued.text
        choose(owner, "automation", "revoke")
        processor = WorkflowProcessor(engine, None)
        with Session(engine) as db:
            processor.schedule(db, WorkflowTick(kind="reminders"), datetime.now(UTC))
            db.commit()
        processor.pending()
        with Session(engine) as db:
            row = db.get(WorkflowRun, UUID(queued.json()["id"]))
            assert row.status == "failed" and "permissions" in row.error
            result = db.scalar(
                select(AuditEvent).where(
                    AuditEvent.workflow_id == row.id, AuditEvent.action == "workflow_executed"
                )
            )
            assert result.status == "denied" and result.error_code == "access_denied"
            assert result.correlation_id == row.id and result.actor_type == "automation"
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(WorkflowRun)
                    .where(WorkflowRun.workspace_id == workspace)
                )
                == 1
            )
