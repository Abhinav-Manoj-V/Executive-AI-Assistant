from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.knowledge_service import keywords
from app.meeting_models import Meeting, MeetingAction, MeetingSource
from app.productivity_models import CalendarEvent, MockMail, Reminder, Task


def access(model, workspace: UUID, user: UUID):
    return select(model).where(model.workspace_id == workspace, model.owner_id == user)


def interval(day: date, zone: str, days: int = 1):
    location = ZoneInfo(zone)
    return (
        datetime.combine(day, time.min, tzinfo=location).astimezone(UTC),
        datetime.combine(day + timedelta(days=days), time.min, tzinfo=location).astimezone(UTC),
    )


def entry(
    label: str, detail: str | None = None, href: str | None = None, due: datetime | None = None
):
    return {"label": label, "detail": detail, "href": href, "at": due.isoformat() if due else None}


def group(label: str, items: list[dict]):
    return {"label": label, "items": items}


def event_entry(event: CalendarEvent):
    return entry(
        event.title,
        "All day" if event.all_day else None,
        "/productivity?view=calendar",
        event.starts_at,
    )


def task_entry(task: Task):
    return entry(task.title, task.priority.capitalize(), "/productivity?view=tasks", task.due_at)


def daily_sections(
    db: Session, workspace: UUID, user: UUID, day: date, zone: str, as_of: datetime, *, live=None
):
    start, end = interval(day, zone)
    _, deadline_end = interval(day, zone, 7)
    tasks = access(Task, workspace, user).where(Task.status == "pending")
    overdue = db.scalars(tasks.where(Task.due_at < as_of).order_by(Task.due_at).limit(12))
    pending = db.scalars(
        tasks.where(or_(Task.due_at.is_(None), Task.due_at >= as_of))
        .order_by(
            Task.due_at.asc().nulls_last(),
            Task.created_at,
        )
        .limit(12)
    )
    deadlines = db.scalars(
        tasks.where(Task.due_at >= as_of, Task.due_at < deadline_end)
        .order_by(Task.due_at)
        .limit(12)
    )
    reminders = db.scalars(
        access(Reminder, workspace, user)
        .where(
            Reminder.dismissed.is_(False),
            Reminder.due_at < end,
        )
        .order_by(Reminder.due_at)
        .limit(12)
    )
    meetings = db.execute(
        select(Meeting, MeetingAction)
        .join(
            MeetingSource,
            MeetingSource.meeting_id == Meeting.id,
        )
        .join(MeetingAction, MeetingAction.source_id == MeetingSource.id)
        .where(
            Meeting.workspace_id == workspace,
            Meeting.owner_id == user,
            MeetingAction.status == "pending",
        )
        .order_by(Meeting.held_at.desc(), MeetingAction.line)
        .limit(10)
    )
    if live is None:
        events = db.scalars(
            access(CalendarEvent, workspace, user)
            .where(
                CalendarEvent.cancelled.is_(False),
                CalendarEvent.starts_at < end,
                CalendarEvent.ends_at > start,
            )
            .order_by(CalendarEvent.starts_at)
            .limit(20)
        )
        mail = db.scalars(
            access(MockMail, workspace, user)
            .where(MockMail.direction == "inbox", MockMail.important.is_(True))
            .order_by(MockMail.created_at.desc())
            .limit(10)
        )
        calendar_items = [event_entry(item) for item in events]
        mail_items = [
            entry(item.subject, item.sender, "/productivity", item.created_at) for item in mail
        ]
    else:
        calendar_items = [live_event_entry(item) for item in live["calendar"]]
        mail_items = [
            entry(item["subject"], item["sender"], "/integrations") for item in live["inbox"]
        ]
    return [
        group("Today’s meetings", calendar_items),
        group("Important email", mail_items),
        group("Pending tasks", [task_entry(item) for item in pending]),
        group("Overdue tasks", [task_entry(item) for item in overdue]),
        group("Upcoming deadlines", [task_entry(item) for item in deadlines]),
        group(
            "Follow-ups",
            [
                entry(item.title, "Reminder", "/productivity?view=tasks", item.due_at)
                for item in reminders
            ]
            + [
                entry(action.title, meeting.title, f"/meetings?meeting={meeting.id}")
                for meeting, action in meetings
            ],
        ),
    ]


def relevant(text: str, terms: set[str]) -> bool:
    return bool(keywords(text) & terms)


def live_event_entry(event):
    return entry(
        event.title, "All day" if event.all_day else None, "/integrations", event.starts_at
    )


def prep_sections(db: Session, event, *, live_mail=None):
    workspace, user = event.workspace_id, event.owner_id
    terms = keywords(event.title) - {"meeting", "review", "project", "weekly", "catch", "update"}
    if not terms:
        terms = keywords(event.title)
    recent = db.scalars(
        select(Meeting)
        .where(
            Meeting.workspace_id == workspace,
            Meeting.held_at < event.starts_at,
            or_(Meeting.owner_id == user, Meeting.visibility == "workspace"),
        )
        .order_by(Meeting.held_at.desc())
        .limit(60)
    )
    meetings = [
        item
        for item in recent
        if relevant(item.title + " " + (item.series or ""), terms)
        or any(email in event.attendees for email in item.attendees)
    ][:5]
    if live_mail is None:
        mail = db.scalars(
            access(MockMail, workspace, user)
            .where(MockMail.direction == "inbox")
            .order_by(MockMail.created_at.desc())
            .limit(80)
        )
        matching_mail = [
            entry(item.subject, item.sender, "/productivity", item.created_at)
            for item in mail
            if item.sender in event.attendees or relevant(item.subject, terms)
        ][:8]
    else:
        matching_mail = [
            entry(item["subject"], item["sender"], "/integrations") for item in live_mail
        ]
    decisions, actions, questions = [], [], []
    for meeting in meetings:
        href = f"/meetings?meeting={meeting.id}"
        source = db.scalar(
            select(MeetingSource)
            .where(
                MeetingSource.meeting_id == meeting.id,
                MeetingSource.state == "ready",
            )
            .order_by(MeetingSource.created_at.desc())
            .limit(1)
        )
        if not source:
            continue
        lines = source.lines or []
        for number in (source.summary or {}).get("decisions", [])[:4]:
            if 1 <= number <= len(lines):
                decisions.append(entry(lines[number - 1]["text"][:400], meeting.title, href))
        pending = db.scalars(
            select(MeetingAction)
            .where(
                MeetingAction.source_id == source.id,
                MeetingAction.status == "pending",
            )
            .order_by(MeetingAction.line)
            .limit(4)
        )
        actions.extend(entry(item.title, meeting.title, href) for item in pending)
        questions.extend(
            entry(line["text"][:400], meeting.title, href)
            for line in lines[:100]
            if line["text"].endswith("?") or line["text"].casefold().startswith("question:")
        )
    return [
        group("Meeting", [event_entry(event) if live_mail is None else live_event_entry(event)]),
        group("Participants", [entry(person) for person in event.attendees]),
        group(
            "Previous meetings",
            [
                entry(item.title, item.series, f"/meetings?meeting={item.id}", item.held_at)
                for item in meetings
            ],
        ),
        group("Relevant email", matching_mail),
        group("Previous decisions", decisions[:10]),
        group("Pending action items", actions[:10]),
        group("Open questions", questions[:10]),
    ]
