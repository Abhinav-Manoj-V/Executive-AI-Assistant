import csv
from datetime import UTC, datetime
from io import StringIO
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.audit import audit
from app.audit_api import Filters, bounds
from app.models import AuditEvent, Workspace
from app.provision import provision_member
from tests.test_accounts import API, client_for, login, register, signup_form
from tests.test_capabilities import DRAFT, PRODUCTIVITY, choose, decide, propose
from tests.test_capabilities import environment as environment

AUDIT = API + "/audit"


def test_local_date_ranges_follow_timezone_and_daylight_saving():
    now = datetime(2026, 3, 8, 21, tzinfo=UTC)
    start, end = bounds(Filters(), now, ZoneInfo("America/New_York"))
    assert start == datetime(2026, 3, 8, 5, tzinfo=UTC)
    assert end == datetime(2026, 3, 9, 4, tzinfo=UTC)
    start, end = bounds(Filters(period="yesterday"), now, ZoneInfo("Asia/Kolkata"))
    assert start == datetime(2026, 3, 7, 18, 30, tzinfo=UTC)
    assert end == datetime(2026, 3, 8, 18, 30, tzinfo=UTC)


def test_outcomes_scoping_append_only_and_exports(environment):
    settings, engine = environment
    with (
        client_for(settings) as owner,
        client_for(settings) as admin,
        client_for(settings) as other,
    ):
        assert owner.get(AUDIT).status_code == 401
        profile, _ = register(owner, signup_form())
        scope = UUID(profile["active_workspace"]["id"])
        assert owner.post(PRODUCTIVITY + "/approvals", json=DRAFT).status_code == 403
        choose(owner, "mail_send")
        rejected = propose(owner, body="CONFIDENTIAL FIXTURE")
        pending = propose(owner)
        assert decide(owner, rejected, "reject").status_code == 200
        assert owner.get(AUDIT).json()["pending_approvals"] == 1
        response = decide(owner, pending)
        assert response.status_code == 200
        assert decide(owner, pending).status_code == 200
        assert owner.get(AUDIT).json()["pending_approvals"] == 0
        emails = owner.get(AUDIT, params={"application": "mock_mail", "status": "completed"})
        assert emails.status_code == 200, emails.text
        events = emails.json()["events"]
        assert len(events) == 1 and events[0]["approval_id"] == pending
        assert events[0]["mode"] == "mock"
        assert events[0]["correlation_id"] == response.headers["x-correlation-id"]
        assert owner.put(AUDIT + "/" + events[0]["id"], json={}).status_code == 405
        assert owner.get(AUDIT, params={"period": "custom"}).status_code == 422
        assert owner.get(AUDIT, params={"status": "rejected"}).json()["total"] == 1
        assert owner.get(AUDIT, params={"status": "denied"}).json()["total"] >= 1
        response = owner.get(AUDIT + "/export/csv", params={"application": "mock_mail"})
        assert response.headers["content-disposition"].startswith("attachment")
        assert next(csv.DictReader(StringIO(response.text)))["approval_id"] == pending
        assert "CONFIDENTIAL FIXTURE" not in response.text
        assert "recipient@example.test" not in response.text
        printed = owner.get(AUDIT + "/export/print")
        assert printed.status_code == 200 and "Audit &amp; Activity" in printed.text
        assert "CONFIDENTIAL FIXTURE" not in printed.text

        register(other, signup_form())
        assert other.get(AUDIT + "/" + events[0]["id"]).status_code == 404
        assert other.get(AUDIT + "/export/csv").text.find(events[0]["id"]) == -1
        form = signup_form()
        with Session(engine) as db:
            provision_member(
                db,
                email=form["email"].lower(),
                full_name="Scoped admin",
                slug=db.get(Workspace, scope).slug,
                workspace_name=None,
                role="administrator",
                password=form["password"],
            )
            db.commit()
        assert login(admin, form["email"], form["password"]).status_code == 204
        assert admin.get(AUDIT + "/" + events[0]["id"]).status_code == 404
        security = admin.get(AUDIT).json()["events"]
        assert any(row["action"] == "authorization_denied" for row in security)
        assert all(row["category"] in {"security", "account", "permissions"} for row in security)
        assert all(row["correlation_id"] is None for row in security)
        assert "email_sent" not in admin.get(AUDIT + "/export/csv").text

        with Session(engine) as db:
            event = db.scalar(select(AuditEvent).where(AuditEvent.id == UUID(events[0]["id"])))
            audit(
                db,
                scope,
                event.actor_id,
                "workflow_executed",
                actor_type="automation",
                category="automation",
                status="failed",
                application="n8n",
                error_code="processing_failed",
            )
            db.commit()
        summary = owner.get(AUDIT).json()["daily_summary"]
        assert summary["failed"] == 1 and summary["completed"] == 0
        for mutation in (
            "UPDATE audit_events SET action = 'fake' WHERE id = :key",
            "DELETE FROM audit_events WHERE id = :key",
        ):
            with engine.begin() as connection, pytest.raises(ProgrammingError, match="append-only"):
                connection.execute(text(mutation), {"key": UUID(events[0]["id"])})
                connection.rollback()
