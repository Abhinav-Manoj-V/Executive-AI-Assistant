from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.identity_api import Identity
from app.models import Workspace
from app.productivity_models import CalendarEvent, MockMail, ProductivitySeed, Reminder, Task
from app.productivity_schemas import (
    Availability,
    CreateEvent,
    EventCard,
    EventFields,
    MailDetail,
    ProductivityStatus,
    ReminderInput,
    SendEmail,
    Slot,
    TaskInput,
    ThreadMessage,
    UpdateEvent,
)


def owner(identity: Identity) -> dict:
    return {"workspace_id": identity.workspace.id, "owner_id": identity.user.id}


def scoped(model, identity: Identity):
    return select(model).filter_by(**owner(identity))


def owned(db: Session, model, identity: Identity, key: UUID, *, lock: bool = False):
    query = scoped(model, identity).where(model.id == key)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404, "This record is unavailable.")
    return row


def versioned(row, revision: int):
    if row.revision != revision or getattr(row, "cancelled", False):
        raise HTTPException(409, "This record changed. Reload it before reviewing a new action.")
    return row


def as_utc(value: datetime, timezone: str) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC)
    zone = ZoneInfo(timezone)
    alternatives = set()
    for fold in (0, 1):
        instant = value.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == value:
            alternatives.add(instant)
    if len(alternatives) != 1:
        raise HTTPException(422, "Enter an unambiguous local time or supply a UTC offset.")
    return alternatives.pop()


def day_window(identity: Identity, start: date, days: int) -> tuple[datetime, datetime]:
    zone = ZoneInfo(identity.user.timezone)
    return (
        datetime.combine(start, time.min, zone).astimezone(UTC),
        datetime.combine(start + timedelta(days=days), time.min, zone).astimezone(UTC),
    )


def normalize_event(edit: EventFields, identity: Identity) -> tuple[datetime, datetime]:
    timezone = identity.user.timezone
    start, end = as_utc(edit.starts_at, timezone), as_utc(edit.ends_at, timezone)
    if edit.all_day:
        zone = ZoneInfo(timezone)
        if any(point.astimezone(zone).time() != time.min for point in (start, end)):
            raise HTTPException(422, "An all-day event must start and end at local midnight.")
    if start >= end:
        raise HTTPException(422, "The event must end after it starts.")
    return start, end


class MockEmailProvider:
    def messages(self, db: Session, identity: Identity, folder="inbox", query="", important=False):
        selection = scoped(MockMail, identity).where(MockMail.direction == folder)
        if query:
            selection = selection.where(
                or_(
                    MockMail.sender.icontains(query, autoescape=True),
                    MockMail.recipient.icontains(query, autoescape=True),
                    MockMail.subject.icontains(query, autoescape=True),
                    MockMail.body.icontains(query, autoescape=True),
                )
            )
        if important:
            selection = selection.where(MockMail.important.is_(True))
        return db.scalars(selection.order_by(MockMail.created_at.desc(), MockMail.id.desc())).all()

    def detail(self, db: Session, identity: Identity, key: UUID) -> MailDetail:
        mail = owned(db, MockMail, identity, key)
        thread = db.scalars(
            scoped(MockMail, identity)
            .where(MockMail.thread_id == mail.thread_id)
            .order_by(MockMail.created_at, MockMail.id)
        )
        body = " ".join(mail.body.split())
        return MailDetail(
            **ThreadMessage.model_validate(mail).model_dump(),
            summary=body[:240] + ("…" if len(body) > 240 else ""),
            thread=[ThreadMessage.model_validate(item) for item in thread],
        )

    def send(self, db: Session, identity: Identity, draft: SendEmail) -> str:
        thread = uuid4()
        if draft.reply_to_id:
            thread = owned(db, MockMail, identity, draft.reply_to_id).thread_id
        db.add(
            MockMail(
                **owner(identity),
                thread_id=thread,
                direction="sent",
                sender=identity.user.email,
                recipient=draft.recipient,
                subject=draft.subject,
                body=draft.body,
                important=False,
            )
        )
        return "Simulated email added to Sent."


def lock_calendar(db: Session, identity: Identity) -> None:
    db.scalar(select(Workspace.id).where(Workspace.id == identity.workspace.id).with_for_update())


class MockCalendarProvider:
    def events(self, db: Session, identity: Identity, start: datetime, end: datetime, exclude=None):
        query = scoped(CalendarEvent, identity).where(
            CalendarEvent.cancelled.is_(False),
            CalendarEvent.starts_at < end,
            CalendarEvent.ends_at > start,
        )
        if exclude is not None:
            query = query.where(CalendarEvent.id != exclude)
        return db.scalars(query.order_by(CalendarEvent.starts_at, CalendarEvent.id)).all()

    def availability(
        self, db: Session, identity: Identity, start: datetime, end: datetime, exclude=None
    ) -> Availability:
        if end <= start:
            raise HTTPException(422, "The end must follow the start.")
        if exclude:
            owned(db, CalendarEvent, identity, exclude)
        duration = end - start
        horizon = end + timedelta(days=7)
        booked = self.events(db, identity, start, horizon, exclude)
        conflicts = [event for event in booked if event.starts_at < end]
        cursor = start
        suggestions: list[Slot] = []
        while len(suggestions) < 3 and cursor + duration <= horizon:
            overlap = [
                event
                for event in booked
                if event.starts_at < cursor + duration and event.ends_at > cursor
            ]
            if overlap:
                cursor = max(event.ends_at for event in overlap)
            else:
                suggestions.append(Slot(starts_at=cursor, ends_at=cursor + duration))
                cursor += duration
        return Availability(
            conflicts=[EventCard.model_validate(event) for event in conflicts],
            suggestions=suggestions,
        )

    def save(self, db: Session, identity: Identity, data: CreateEvent | UpdateEvent) -> str:
        # Serialize conflict checks and calendar writes across this workspace.
        lock_calendar(db, identity)
        existing = None
        if isinstance(data, UpdateEvent):
            existing = versioned(
                owned(db, CalendarEvent, identity, data.event_id, lock=True), data.revision
            )
        fields = data.model_dump(exclude={"action", "event_id", "revision"})
        if self.events(
            db, identity, data.starts_at, data.ends_at, existing.id if existing else None
        ):
            raise HTTPException(
                409, "The slot now conflicts with another event. Check availability."
            )
        if existing is None:
            db.add(CalendarEvent(**owner(identity), **fields, revision=1, cancelled=False))
            return "Simulated calendar event created."
        for key, value in fields.items():
            setattr(existing, key, value)
        existing.revision += 1
        return "Simulated calendar event updated."


email_provider = MockEmailProvider()
calendar_provider = MockCalendarProvider()


def task_rows(db: Session, identity: Identity):
    return db.scalars(
        scoped(Task, identity).order_by(
            Task.status.desc(), Task.due_at.nulls_last(), Task.created_at
        )
    ).all()


def reminder_rows(db: Session, identity: Identity):
    return db.scalars(
        scoped(Reminder, identity).order_by(Reminder.dismissed, Reminder.due_at, Reminder.id)
    ).all()


def save_task(db: Session, identity: Identity, data: TaskInput, row: Task | None = None) -> Task:
    if data.email_id:
        owned(db, MockMail, identity, data.email_id)
    values = data.model_dump(exclude={"revision"})
    if data.due_at:
        values["due_at"] = as_utc(data.due_at, identity.user.timezone)
    if row is None:
        row = Task(**owner(identity), **values, revision=1)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.revision += 1
    return row


def save_reminder(
    db: Session, identity: Identity, data: ReminderInput, row: Reminder | None = None
) -> Reminder:
    if data.task_id:
        owned(db, Task, identity, data.task_id, lock=True)
    values = data.model_dump()
    values["due_at"] = as_utc(data.due_at, identity.user.timezone)
    if row is None:
        row = Reminder(**owner(identity), **values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
    return row


def productivity_status(db: Session, identity: Identity) -> ProductivityStatus:
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(identity.user.timezone)).date()
    events = calendar_provider.events(db, identity, *day_window(identity, today, 1))
    pending = [task for task in task_rows(db, identity) if task.status == "pending"]
    return ProductivityStatus(
        important_emails=len(email_provider.messages(db, identity, important=True)),
        today_events=[EventCard.model_validate(event) for event in events],
        pending_tasks=len(pending),
        overdue_tasks=sum(task.due_at is not None and task.due_at < now for task in pending),
        due_reminders=sum(
            not row.dismissed and row.due_at <= now for row in reminder_rows(db, identity)
        ),
    )


def seed_workspace(db: Session, identity: Identity) -> bool:
    scope = owner(identity)
    claimed = db.scalar(
        insert(ProductivitySeed)
        .values(**scope)
        .on_conflict_do_nothing()
        .returning(ProductivitySeed.owner_id)
    )
    if claimed is None:
        return False
    lock_calendar(db, identity)
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(identity.user.timezone)).date()
    zone = ZoneInfo(identity.user.timezone)
    thread = uuid4()
    project_mail = MockMail(
        **scope,
        thread_id=thread,
        direction="inbox",
        sender="maya@example.test",
        recipient=identity.user.email,
        subject="Project review agenda",
        important=True,
        body="Could you confirm the project review agenda and send the updated milestones?",
        created_at=now - timedelta(minutes=12),
    )
    db.add_all(
        [
            project_mail,
            MockMail(
                **scope,
                thread_id=thread,
                direction="inbox",
                sender="maya@example.test",
                recipient=identity.user.email,
                subject="Project review planning",
                important=False,
                body="Please bring a draft timeline for the next review.",
                created_at=now - timedelta(days=1),
            ),
            MockMail(
                **scope,
                thread_id=uuid4(),
                direction="inbox",
                sender="ops@example.test",
                recipient=identity.user.email,
                subject="Operations handover",
                important=False,
                body="The weekly handover notes are ready for review.",
                created_at=now - timedelta(hours=2),
            ),
        ]
    )
    db.flush()
    for day, hour, title in (
        (today, 14, "Budget review"),
        (today + timedelta(days=1), 11, "Operations sync"),
    ):
        start = datetime.combine(day, time(hour), zone).astimezone(UTC)
        end = start + timedelta(minutes=30)
        if not calendar_provider.events(db, identity, start, end):
            db.add(
                CalendarEvent(
                    **scope,
                    title=title,
                    starts_at=start,
                    ends_at=end,
                    attendees=["ops@example.test"],
                    all_day=False,
                    cancelled=False,
                    revision=1,
                )
            )
    task = Task(
        **scope,
        title="Review project milestones",
        priority="high",
        status="pending",
        due_at=now - timedelta(hours=1),
        email_id=project_mail.id,
        revision=1,
    )
    db.add(task)
    db.flush()
    db.add(
        Reminder(
            **scope,
            title="Follow up on the review agenda",
            due_at=now - timedelta(minutes=15),
            task_id=task.id,
            dismissed=False,
        )
    )
    return True
