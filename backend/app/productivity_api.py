from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.approvals import (
    create_approval,
    decide_approval,
    locked_approval,
    revise_approval,
    validate_action,
)
from app.assistant_schemas import ApprovalCard, ApprovalDecision, approval_card
from app.capabilities import action_keys, require
from app.identity_api import CurrentIdentity, Db, audit, same_origin
from app.models import ActionApproval
from app.productivity_models import Reminder, Task
from app.productivity_schemas import (
    Action,
    Availability,
    EventCard,
    MailCard,
    MailDetail,
    ProductivityStatus,
    ReminderCard,
    ReminderInput,
    TaskCard,
    TaskInput,
    TaskUpdate,
)
from app.productivity_service import (
    as_utc,
    calendar_provider,
    day_window,
    email_provider,
    owned,
    productivity_status,
    reminder_rows,
    save_reminder,
    save_task,
    scoped,
    seed_workspace,
    task_rows,
    versioned,
)

router = APIRouter(prefix="/api/v1/productivity")
mutation = [Depends(same_origin)]


def record_local(db, identity, action, category, application, permission, resource_id=None):
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        action,
        category=category,
        status="completed",
        application=application,
        permission=permission,
        resource_id=resource_id,
        mode="mock" if application.startswith("mock_") else "local",
    )


@router.get("/status")
def status(db: Db, identity: CurrentIdentity) -> ProductivityStatus:
    return productivity_status(db, identity)


@router.post("/demo", dependencies=mutation)
def load_demo(db: Db, identity: CurrentIdentity):
    loaded = seed_workspace(db, identity)
    db.commit()
    return {"loaded": loaded}


@router.get("/mail", response_model=list[MailCard])
def mail(
    db: Db,
    identity: CurrentIdentity,
    folder: Literal["inbox", "sent"] = "inbox",
    query: str = Query(default="", max_length=160),
    important: bool = False,
):
    require(db, identity, ("mail_read",), "Open the mock inbox.")
    result = email_provider.messages(db, identity, folder, query.strip(), important)
    record_local(db, identity, "email_retrieved", "email", "mock_mail", "mail_read")
    db.commit()
    return result


@router.get("/mail/{key}")
def read_mail(key: UUID, db: Db, identity: CurrentIdentity) -> MailDetail:
    require(db, identity, ("mail_read",), "Open an email thread.")
    result = email_provider.detail(db, identity, key)
    record_local(db, identity, "email_retrieved", "email", "mock_mail", "mail_read", key)
    db.commit()
    return result


@router.get("/events", response_model=list[EventCard])
def events(day: date, db: Db, identity: CurrentIdentity, days: int = Query(default=1, ge=1, le=7)):
    require(db, identity, ("calendar_read",), "Read calendar events.")
    result = calendar_provider.events(db, identity, *day_window(identity, day, days))
    record_local(db, identity, "calendar_retrieved", "calendar", "mock_calendar", "calendar_read")
    db.commit()
    return result


@router.get("/availability")
def availability(
    starts_at: datetime,
    ends_at: datetime,
    db: Db,
    identity: CurrentIdentity,
    exclude: UUID | None = None,
) -> Availability:
    require(db, identity, ("calendar_read",), "Check calendar availability.")
    timezone = identity.user.timezone
    return calendar_provider.availability(
        db, identity, as_utc(starts_at, timezone), as_utc(ends_at, timezone), exclude
    )


@router.get("/tasks", response_model=list[TaskCard])
def tasks(db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Read tasks and follow-ups.")
    return task_rows(db, identity)


@router.post("/tasks", dependencies=mutation, response_model=TaskCard, status_code=201)
def create_task(data: TaskInput, db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Create a workspace task.")
    row = save_task(db, identity, data)
    db.flush()
    record_local(db, identity, "task_created", "tasks", "tasks", "tasks", row.id)
    db.commit()
    return row


@router.post("/tasks/{key}", dependencies=mutation, response_model=TaskCard)
def update_task(key: UUID, data: TaskUpdate, db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Update a workspace task.")
    row = versioned(owned(db, Task, identity, key, lock=True), data.revision)
    save_task(db, identity, data, row)
    record_local(db, identity, "task_updated", "tasks", "tasks", "tasks", row.id)
    db.commit()
    return row


@router.get("/reminders", response_model=list[ReminderCard])
def reminders(db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Read workspace reminders.")
    return reminder_rows(db, identity)


@router.post("/reminders", dependencies=mutation, response_model=ReminderCard, status_code=201)
def create_reminder(data: ReminderInput, db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Create a reminder.")
    row = save_reminder(db, identity, data)
    db.flush()
    record_local(db, identity, "reminder_created", "reminders", "reminders", "tasks", row.id)
    db.commit()
    return row


@router.post("/reminders/{key}", dependencies=mutation, response_model=ReminderCard)
def update_reminder(key: UUID, data: ReminderInput, db: Db, identity: CurrentIdentity):
    require(db, identity, ("tasks",), "Update a reminder.")
    row = owned(db, Reminder, identity, key, lock=True)
    save_reminder(db, identity, data, row)
    record_local(db, identity, "reminder_updated", "reminders", "reminders", "tasks", row.id)
    db.commit()
    return row


@router.get("/approvals")
def approvals(db: Db, identity: CurrentIdentity) -> list[ApprovalCard]:
    rows = db.scalars(
        scoped(ActionApproval, identity).order_by(
            ActionApproval.created_at.desc(), ActionApproval.id.desc()
        )
    )
    return [approval_card(row) for row in rows]


@router.post("/approvals", dependencies=mutation, status_code=201)
def propose(action: Action, db: Db, identity: CurrentIdentity) -> ApprovalCard:
    require(db, identity, action_keys(action), "Prepare the operation for review.")
    approval = create_approval(db, identity, validate_action(db, identity, action))
    db.commit()
    return approval_card(approval)


@router.post("/approvals/{key}/edit", dependencies=mutation)
def edit(key: UUID, action: Action, db: Db, identity: CurrentIdentity) -> ApprovalCard:
    return approval_card(revise_approval(db, identity, locked_approval(db, identity, key), action))


@router.post("/approvals/{key}/decision", dependencies=mutation)
def decide(key: UUID, data: ApprovalDecision, db: Db, identity: CurrentIdentity) -> ApprovalCard:
    return approval_card(
        decide_approval(db, identity, locked_approval(db, identity, key), data.decision)
    )
