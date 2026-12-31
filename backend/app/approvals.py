from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.audit import LOCAL_OPERATIONS
from app.capabilities import LIFETIME, action_keys, business_approver, require, verify_version
from app.identity_api import Identity, apply_meeting_policy, audit
from app.knowledge_models import KnowledgeChunk, KnowledgeDocument
from app.knowledge_sources import internal_source
from app.meeting_models import Meeting
from app.models import ActionApproval
from app.productivity_models import CalendarEvent, MockMail, Reminder, Task
from app.productivity_schemas import (
    Action,
    CancelEvent,
    CreateEvent,
    DeleteDocument,
    DeleteTask,
    EditMeeting,
    PrivacyChange,
    SendEmail,
    ShareDocument,
    UpdateEvent,
)
from app.productivity_service import (
    calendar_provider,
    email_provider,
    lock_calendar,
    normalize_event,
    owned,
    owner,
    scoped,
    versioned,
)

action_adapter = TypeAdapter(Action)


def stored_action(approval: ActionApproval) -> Action:
    try:
        return action_adapter.validate_python({**approval.payload, "action": approval.action})
    except ValidationError as exc:
        raise HTTPException(409, "This approval contains invalid parameters.") from exc


def validate_action(db: Session, identity: Identity, action: Action) -> Action:
    if isinstance(action, PrivacyChange):
        if identity.member.role != "administrator":
            raise HTTPException(403, "Administrator access is required.")
    if isinstance(action, SendEmail) and action.reply_to_id:
        owned(db, MockMail, identity, action.reply_to_id)
    if isinstance(action, CreateEvent | UpdateEvent):
        exclude = None
        if isinstance(action, UpdateEvent):
            exclude = versioned(
                owned(db, CalendarEvent, identity, action.event_id), action.revision
            ).id
        start, end = normalize_event(action, identity)
        if calendar_provider.events(db, identity, start, end, exclude):
            raise HTTPException(
                409, "The selected slot conflicts with another event. Check availability."
            )
        return action.model_copy(update={"starts_at": start, "ends_at": end})
    if isinstance(action, CancelEvent):
        event = versioned(owned(db, CalendarEvent, identity, action.event_id), action.revision)
        return action.model_copy(
            update={
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
                "attendees": event.attendees,
            }
        )
    if isinstance(action, DeleteTask):
        task = versioned(owned(db, Task, identity, action.task_id), action.revision)
        count = db.scalar(
            scoped(Reminder, identity)
            .where(Reminder.task_id == task.id)
            .with_only_columns(func.count())
        )
        return action.model_copy(update={"title": task.title, "reminder_count": count})
    if isinstance(action, EditMeeting):
        meeting = versioned(owned(db, Meeting, identity, action.meeting_id), action.revision)
        if action.visibility is None:
            return action.model_copy(update={"visibility": meeting.visibility})
    if isinstance(action, DeleteDocument | ShareDocument):
        doc = versioned(owned(db, KnowledgeDocument, identity, action.document_id), action.revision)
        if doc.state == "deleting":
            raise HTTPException(409, "This document is being removed.")
        if isinstance(action, ShareDocument) and doc.origin_id:
            origin = internal_source(db, doc.kind, doc.origin_id, doc.workspace_id, doc.owner_id)
            if not origin.shareable:
                raise HTTPException(403, "This source cannot be shared.")
        return action.model_copy(update={"title": doc.title})
    return action


def create_approval(
    db: Session,
    identity: Identity,
    action: Action,
    conversation_id: UUID | None = None,
    supersedes_id: UUID | None = None,
    *,
    workflow_id: UUID | None = None,
) -> ActionApproval:
    if not isinstance(action, PrivacyChange):
        business_approver(identity)
    snapshot = require(
        db, identity, action_keys(action), "Prepare a sensitive operation for review."
    )
    proposal = ActionApproval(
        permission_versions=snapshot,
        **owner(identity),
        conversation_id=conversation_id,
        action=action.action,
        payload=action.model_dump(mode="json", exclude={"action"}),
        supersedes_id=supersedes_id,
    )
    db.add(proposal)
    db.flush()
    audit(
        db,
        proposal.workspace_id,
        proposal.owner_id,
        "assistant_proposed",
        approval_id=proposal.id,
        resource_id=conversation_id,
        actor_type="assistant" if conversation_id else "user",
        workflow_id=workflow_id,
    )
    return proposal


def locked_approval(db: Session, identity: Identity, key: UUID) -> ActionApproval:
    return owned(db, ActionApproval, identity, key, lock=True)


def execute_action(db: Session, identity: Identity, action: Action) -> str:
    if isinstance(action, PrivacyChange):
        changed = apply_meeting_policy(db, identity, action.meeting_visibility)
        label = "workspace members" if action.meeting_visibility == "workspace" else "private"
        return (
            f"Default meeting privacy changed to {label}."
            if changed
            else f"Default meeting privacy was already set to {label}."
        )
    if isinstance(action, SendEmail):
        return email_provider.send(db, identity, action)
    if isinstance(action, CreateEvent | UpdateEvent):
        return calendar_provider.save(db, identity, action)
    if isinstance(action, CancelEvent):
        lock_calendar(db, identity)
        event = versioned(
            owned(db, CalendarEvent, identity, action.event_id, lock=True), action.revision
        )
        event.cancelled = True
        event.revision += 1
        return "Simulated calendar event cancelled."
    if isinstance(action, DeleteTask):
        task = versioned(owned(db, Task, identity, action.task_id, lock=True), action.revision)
        refreshed = validate_action(db, identity, action)
        if refreshed != action:
            raise HTTPException(409, "The task reminders changed. Request a new review.")
        db.delete(task)
        return "Task and its linked reminders were deleted."
    if isinstance(action, EditMeeting):
        meeting = versioned(
            owned(db, Meeting, identity, action.meeting_id, lock=True), action.revision
        )
        for name, value in action.model_dump(exclude={"action", "meeting_id", "revision"}).items():
            setattr(meeting, name, value)
        meeting.revision += 1
        return "Meeting record updated."
    if isinstance(action, DeleteDocument | ShareDocument):
        doc = versioned(
            owned(db, KnowledgeDocument, identity, action.document_id, lock=True), action.revision
        )
        validate_action(db, identity, action)
        doc.revision += 1
        doc.error = None
        if isinstance(action, ShareDocument):
            doc.visibility, doc.state = "workspace", "queued"
            return "Document shared with workspace members and queued for re-indexing."
        doc.state, doc.upload = "deleting", None
        db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
        return "Document removed from search and queued for permanent deletion."
    raise RuntimeError("Unregistered approval action.")


def decide_approval(
    db: Session, identity: Identity, approval: ActionApproval, decision: str
) -> ActionApproval:
    if approval.action != "set_meeting_visibility":
        business_approver(identity)
    finished = "approved" if decision == "approve" else "rejected"
    if approval.status == finished and approval.resolution is None:
        return approval
    if approval.status != "pending":
        raise HTTPException(409, "This version has already been resolved.")
    if approval.created_at + LIFETIME <= datetime.now(UTC):
        finish_failure(db, identity, approval, "expired")
        raise HTTPException(409, "This approval expired. Request a new review.")
    if decision == "approve":
        action = stored_action(approval)
        if isinstance(action, PrivacyChange) and identity.member.role != "administrator":
            raise HTTPException(403, "Administrator access is required.")
        try:
            snapshot = require(
                db, identity, action_keys(action), "Execute the reviewed action.", request=False
            )
            if not verify_version(snapshot, approval.permission_versions):
                raise HTTPException(409, "Permissions changed. Request a new review.")
            with db.begin_nested():
                approval.result = execute_action(db, identity, action)
                approval.status = finished
                approval.decided_at = datetime.now(UTC)
        except HTTPException as exc:
            finish_failure(
                db, identity, approval, "failed", str(exc.detail), denied=exc.status_code == 403
            )
            raise
    approval.status = finished
    approval.decided_at = datetime.now(UTC)
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "assistant_" + finished,
        approval_id=approval.id,
    )
    if decision == "approve" and approval.action in LOCAL_OPERATIONS:
        event, category, application = LOCAL_OPERATIONS[approval.action]
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            event,
            category=category,
            status="completed",
            application=application,
            approval_id=approval.id,
            permission=", ".join(action_keys(stored_action(approval))) or None,
            mode="mock" if application.startswith("mock_") else "local",
        )
    db.commit()
    return approval


def finish_failure(db, identity, approval, state, receipt=None, *, denied=False):
    approval.status, approval.resolution = "rejected", state
    approval.resolution_detail = receipt[:512] if receipt else None
    approval.decided_at = datetime.now(UTC)
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "approval_" + state,
        approval_id=approval.id,
        status="denied" if denied else state,
        error_code="access_denied" if denied else "operation_failed" if state == "failed" else None,
    )
    db.commit()


def revise_approval(
    db: Session, identity: Identity, approval: ActionApproval, action: Action
) -> ActionApproval:
    previous = stored_action(approval)
    if not isinstance(previous, PrivacyChange):
        business_approver(identity)
    if approval.created_at + LIFETIME <= datetime.now(UTC):
        raise HTTPException(409, "This approval expired. Request a new review.")
    if action.action != previous.action or any(
        getattr(previous, key, None) != getattr(action, key, None)
        for key in ("event_id", "task_id", "reply_to_id", "revision", "meeting_id", "document_id")
    ):
        raise HTTPException(422, "An edit must keep the original action and target.")
    candidate = validate_action(db, identity, action)
    if approval.status == "superseded":
        replacement = db.scalar(
            scoped(ActionApproval, identity).where(ActionApproval.supersedes_id == approval.id)
        )
        if replacement is not None and stored_action(replacement) == candidate:
            return replacement
    if approval.status != "pending":
        raise HTTPException(409, "This version has already been resolved.")
    if previous == candidate:
        return approval

    replacement = create_approval(db, identity, candidate, approval.conversation_id, approval.id)
    approval.status = "superseded"
    approval.decided_at = datetime.now(UTC)
    audit(db, identity.workspace.id, identity.user.id, "assistant_edited", approval_id=approval.id)
    db.commit()
    return replacement
