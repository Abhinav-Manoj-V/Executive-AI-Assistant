from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import func, select

from app.approvals import create_approval, stored_action, validate_action
from app.assistant_schemas import approval_card
from app.capabilities import business_approver, require, verify_version
from app.identity_api import CurrentIdentity, Db, audit, same_origin
from app.integration_api import connected, create_live
from app.integration_schemas import EmailWrite, Proposal
from app.knowledge_service import restore_citations
from app.meeting_models import Meeting, MeetingSource
from app.models import ActionApproval
from app.productivity_models import CalendarEvent
from app.productivity_schemas import EmailAddress, SendEmail, Title
from app.workflow_context import access, prep_sections
from app.workflow_live import verify_connections, workflow_keys
from app.workflow_models import WorkflowNotification, WorkflowRun, WorkflowStep
from app.workflow_service import (
    post_source,
    queue_daily,
    queue_live_prep,
    queue_post,
    queue_prep,
    queue_reminders,
)

router = APIRouter(prefix="/api/v1/workflows")
mutation = [Depends(same_origin)]
Kind = Literal["daily", "prep", "post", "reminders"]


class ManualRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    target_id: UUID | None = None
    provider: Literal["mock", "google", "microsoft"] | None = None

    @model_validator(mode="after")
    def target_for_kind(self):
        if (self.kind == "post" and self.target_id is None) or (
            self.target_id is not None and self.kind not in {"prep", "post"}
        ):
            raise ValueError("Meeting workflows require a selected source.")
        return self


class DraftRecipient(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient: EmailAddress
    subject: Title
    body: str


def owned_run(db, identity, key, *, lock=False):
    query = access(WorkflowRun, identity.workspace.id, identity.user.id).where(
        WorkflowRun.id == key
    )
    row = db.scalar(query.with_for_update() if lock else query)
    if not row:
        raise HTTPException(404, "Workflow run unavailable.")
    return row


def run_card(row):
    return {
        "id": row.id,
        "kind": row.kind,
        "trigger": row.trigger,
        "status": row.status,
        "attempts": row.attempts,
        "error": row.error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "title": row.result.get("title") if not row.data.get("provider") else None,
        "provider": row.data.get("provider", "mock"),
    }


@router.get("")
def list_runs(db: Db, identity: CurrentIdentity, kind: Kind | None = None):
    query = access(WorkflowRun, identity.workspace.id, identity.user.id)
    if kind is not None:
        query = query.where(WorkflowRun.kind == kind)
    return [
        run_card(row)
        for row in db.scalars(
            query.order_by(
                WorkflowRun.created_at.desc(),
                WorkflowRun.id.desc(),
            ).limit(100)
        )
    ]


@router.get("/options")
def options(db: Db, identity: CurrentIdentity, request: Request):
    workspace, user = identity.workspace.id, identity.user.id
    now = datetime.now(UTC)
    events = db.scalars(
        access(CalendarEvent, workspace, user)
        .where(
            CalendarEvent.cancelled.is_(False),
            CalendarEvent.ends_at > now,
            CalendarEvent.starts_at <= now + timedelta(days=30),
        )
        .order_by(CalendarEvent.starts_at)
        .limit(50)
    )
    sources = db.execute(
        select(Meeting, MeetingSource)
        .join_from(MeetingSource, Meeting)
        .where(
            Meeting.workspace_id == workspace,
            Meeting.owner_id == user,
        )
        .order_by(MeetingSource.created_at.desc())
        .limit(50)
    )
    return {
        "scheduled_provider": request.app.state.settings.workflow_provider,
        "providers": [
            key for key in ("google", "microsoft") if request.app.state.providers.configured(key)
        ],
        "prep": [{"id": event.id, "label": event.title, "at": event.starts_at} for event in events],
        "post": [
            {"id": source.id, "label": f"{meeting.title} · {source.kind}", "at": source.created_at}
            for meeting, source in sources
        ],
    }


@router.get("/overview")
def overview(db: Db, identity: CurrentIdentity):
    workspace, user = identity.workspace.id, identity.user.id
    briefing = db.scalar(
        access(WorkflowRun, workspace, user)
        .where(
            WorkflowRun.kind == "daily",
            WorkflowRun.status == "completed",
        )
        .order_by(WorkflowRun.created_at.desc())
        .limit(1)
    )
    unread = db.scalar(
        access(WorkflowNotification, workspace, user)
        .with_only_columns(
            func.count(),
        )
        .where(WorkflowNotification.read_at.is_(None))
    )
    meeting = db.execute(
        select(Meeting, MeetingSource)
        .join_from(MeetingSource, Meeting)
        .where(
            Meeting.workspace_id == workspace,
            MeetingSource.state == "ready",
            (Meeting.owner_id == user) | (Meeting.visibility == "workspace"),
        )
        .order_by(Meeting.held_at.desc(), MeetingSource.created_at.desc())
        .limit(1)
    ).one_or_none()
    return {
        "briefing": run_card(briefing) if briefing else None,
        "unread": unread or 0,
        "meeting": {"id": meeting[0].id, "title": meeting[0].title} if meeting else None,
    }


@router.get("/notifications")
def notifications(db: Db, identity: CurrentIdentity):
    rows = db.scalars(
        access(WorkflowNotification, identity.workspace.id, identity.user.id)
        .order_by(
            WorkflowNotification.created_at.desc(),
            WorkflowNotification.id.desc(),
        )
        .limit(50)
    )
    return [
        {
            "id": row.id,
            "kind": row.kind,
            "title": row.title,
            "target_id": row.target_id,
            "created_at": row.created_at,
            "read_at": row.read_at,
        }
        for row in rows
    ]


@router.post("/notifications/{key}/read", dependencies=mutation)
def read(key: UUID, db: Db, identity: CurrentIdentity):
    row = db.scalar(
        access(WorkflowNotification, identity.workspace.id, identity.user.id)
        .where(
            WorkflowNotification.id == key,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Notification unavailable.")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
    db.commit()
    return {"read": True}


@router.post("/run", dependencies=mutation, status_code=202)
def manual_run(data: ManualRun, db: Db, identity: CurrentIdentity, request: Request):
    provider = data.provider or request.app.state.settings.workflow_provider
    require(db, identity, workflow_keys(data.kind, provider), "Run the requested workflow.")
    if provider != "mock" and not request.app.state.providers.configured(provider):
        raise HTTPException(503, "The workflow provider is unavailable.")
    workspace, user = identity.workspace.id, identity.user.id
    now = datetime.now(UTC)
    if data.kind == "daily":
        key = queue_daily(
            db, workspace, user, identity.user.timezone, "manual", now, provider=provider
        )
    elif data.kind == "reminders":
        key = queue_reminders(db, workspace, user, "manual", now, provider=provider)
    elif data.kind == "prep" and provider != "mock":
        if data.target_id is not None:
            raise HTTPException(
                422, "Connected preparation selects the next event from your calendar."
            )
        key = queue_live_prep(db, workspace, user, "manual", now, provider)
    elif data.kind == "prep":
        if data.target_id is None:
            raise HTTPException(422, "Choose a mock calendar event.")
        event = db.scalar(
            access(CalendarEvent, workspace, user).where(
                CalendarEvent.id == data.target_id,
                CalendarEvent.cancelled.is_(False),
                CalendarEvent.ends_at > now,
            )
        )
        if not event:
            raise HTTPException(404, "Calendar event unavailable.")
        key = queue_prep(db, event, "manual", now)
    else:
        found = post_source(db, workspace, user, data.target_id)
        if not found:
            raise HTTPException(404, "Meeting source unavailable.")
        key = queue_post(db, *found, "manual", now, provider=provider)
    row = db.get(WorkflowRun, key)
    result = run_card(row)
    db.commit()
    return result


@router.get("/{key}")
def detail(key: UUID, db: Db, identity: CurrentIdentity):
    row = owned_run(db, identity, key)
    provider = row.data.get("provider", "mock")
    versions = require(
        db, identity, workflow_keys(row.kind, provider), "Read the output of this workflow."
    )
    if provider != "mock":
        verify_connections(db, row)
        if row.status == "completed" and not verify_version(versions, row.data.get("_permissions")):
            raise HTTPException(409, "Workflow permissions changed. Start a new run.")
    steps = list(
        db.scalars(
            select(WorkflowStep)
            .where(WorkflowStep.run_id == key)
            .order_by(
                WorkflowStep.updated_at,
                WorkflowStep.name,
            )
        )
    )
    result = dict(row.result)
    citations = []
    if row.kind == "prep" and row.status == "completed" and provider != "mock":
        event_data = result.pop("event", None)
        mail = result.pop("mail", [])
        if event_data:
            event = SimpleNamespace(
                **{**event_data, "starts_at": datetime.fromisoformat(event_data["starts_at"])},
                workspace_id=row.workspace_id,
                owner_id=row.owner_id,
            )
            result["sections"] = prep_sections(db, event, live_mail=mail)
        citations = restore_citations(
            db, row.workspace_id, row.owner_id, result.pop("references", [])
        )
    if row.kind == "prep" and row.status == "completed" and provider == "mock":
        event = db.scalar(
            access(CalendarEvent, row.workspace_id, row.owner_id).where(
                CalendarEvent.id == row.target_id,
                CalendarEvent.cancelled.is_(False),
            )
        )
        if event and event.revision == row.data["revision"]:
            result["sections"] = prep_sections(db, event)
            citations = restore_citations(
                db, row.workspace_id, row.owner_id, result.get("references", [])
            )
        else:
            result = {"title": "Calendar event changed", "sections": []}
        result.pop("references", None)
    if row.kind == "post":
        source = post_source(db, row.workspace_id, row.owner_id, row.target_id)
        if source:
            result["meeting_id"], result["title"] = str(source[0].id), source[0].title
        else:
            result = {"title": "Meeting source unavailable"}
    return {
        **run_card(row),
        "result": result,
        "citations": citations,
        "steps": [
            {"name": item.name, "status": item.status, "updated_at": item.updated_at}
            for item in steps
        ],
        "approval_id": row.approval_id or result.pop("live_approval_id", None),
    }


@router.post("/{key}/retry", dependencies=mutation, status_code=202)
def retry(key: UUID, db: Db, identity: CurrentIdentity):
    row = owned_run(db, identity, key, lock=True)
    snapshot = require(
        db,
        identity,
        workflow_keys(row.kind, row.data.get("provider", "mock")),
        "Retry the requested workflow.",
    )
    now = datetime.now(UTC)
    if row.status == "failed":
        audit(
            db,
            row.workspace_id,
            row.owner_id,
            "workflow_retried",
            category="automation",
            status="attempted",
            application="n8n" if row.trigger == "n8n" else "workflows",
            workflow_id=row.id,
            correlation_id=row.id,
        )
        row.status, row.error, row.updated_at = "queued", None, now
        row.data = {**row.data, "_permissions": snapshot}
    elif row.status not in {"waiting_review", "waiting_source", "waiting_index", "queued"}:
        raise HTTPException(409, "This workflow is already complete.")
    row.next_at = now
    result = run_card(row)
    db.commit()
    return result


@router.post("/{key}/draft-approval", dependencies=mutation, status_code=202)
def review_draft(key: UUID, data: DraftRecipient, db: Db, identity: CurrentIdentity):
    row = owned_run(db, identity, key, lock=True)
    provider = row.data.get("provider", "mock")
    snapshot = require(
        db, identity, workflow_keys("post", provider), "Review the meeting follow-up draft."
    )
    if (
        row.kind != "post"
        or not row.result.get("draft")
        or not post_source(
            db,
            row.workspace_id,
            row.owner_id,
            row.target_id,
        )
    ):
        raise HTTPException(409, "A reviewed meeting follow-up draft is not ready.")
    if not 1 <= len(data.body.strip()) <= 4000:
        raise HTTPException(422, "Use a draft body between 1 and 4,000 characters.")
    if provider != "mock":
        business_approver(identity)
        verify_connections(db, row, lock=True)
        if not verify_version(snapshot, row.data.get("_permissions")):
            raise HTTPException(409, "Workflow permissions changed. Start a new run.")
        target = "gmail" if provider == "google" else "outlook"
        proposal = Proposal(
            request_id=uuid5(NAMESPACE_URL, f"executive-workflow:{row.id}"),
            payload=EmailWrite(action="send_email", **data.model_dump()),
        )
        receipt = create_live(
            db,
            identity,
            connected(db, identity, provider, target),
            proposal,
            provider,
            snapshot,
            workflow_id=row.id,
            commit=False,
        )
        row.result = {**row.result, "live_approval_id": str(receipt["id"])}
        db.commit()
        return receipt
    action = SendEmail(action="send_email", **data.model_dump())
    if row.approval_id:
        approval = db.get(ActionApproval, row.approval_id)
        if approval and stored_action(approval) == action:
            return approval_card(approval)
        raise HTTPException(409, "Follow-up approval already exists. Edit it in Approvals.")
    proposal = create_approval(
        db, identity, validate_action(db, identity, action), workflow_id=row.id
    )
    db.flush()
    row.approval_id = proposal.id
    result = approval_card(proposal)
    db.commit()
    return result
