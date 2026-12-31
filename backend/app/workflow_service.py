import logging
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import Engine, String, and_, exists, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit import audit
from app.capabilities import guard, permitted, verify_version, versions
from app.knowledge_index import KnowledgeError
from app.knowledge_models import KnowledgeDocument
from app.knowledge_service import KnowledgeService
from app.meeting_models import Meeting, MeetingAction, MeetingSource
from app.models import User, WorkspaceMembership
from app.productivity_models import CalendarEvent, Reminder, Task
from app.workflow_context import access, daily_sections, interval
from app.workflow_live import (
    live_calendar,
    live_window,
    read_live,
    schedule_window,
    verify_connections,
    workflow_connections,
    workflow_keys,
)
from app.workflow_models import WorkflowNotification, WorkflowRun, WorkflowStep, WorkflowTick

logger = logging.getLogger(__name__)
ACTIVE = ("queued", "waiting_source", "waiting_review", "waiting_index")
LOOKAHEAD = timedelta(minutes=90)


class WorkflowDenied(Exception):
    pass


class WorkflowError(Exception):
    pass


def scope(row):
    return row.workspace_id, row.owner_id


def mail_metadata(rows):
    return [{"subject": item["subject"], "sender": item["sender"]} for item in rows]


def run_prefix(provider, connections):
    if provider == "mock":
        return ""
    fingerprint = sha256("|".join(connections.values()).encode()).hexdigest()[:16]
    return f"{provider}:{fingerprint}:"


def queue(
    db: Session,
    workspace: UUID,
    user: UUID,
    kind: str,
    trigger: str,
    run_key: str,
    now: datetime,
    target: UUID | None = None,
    data: dict | None = None,
    *,
    provider="mock",
):
    provider_data = {}
    if provider != "mock":
        provider_data = {
            "provider": provider,
            "connections": workflow_connections(db, workspace, user, kind, provider),
        }
        run_key = run_prefix(provider, provider_data["connections"]) + run_key
    statement = (
        insert(WorkflowRun)
        .values(
            id=uuid4(),
            workspace_id=workspace,
            owner_id=user,
            kind=kind,
            trigger=trigger,
            run_key=run_key,
            target_id=target,
            status="queued",
            data={
                **(data or {}),
                **provider_data,
                "_permissions": versions(db, workspace, user, workflow_keys(kind, provider)),
            },
            result={},
            attempts=0,
            next_at=now,
        )
        .on_conflict_do_nothing(constraint="uq_workflow_run_key")
        .returning(WorkflowRun.id)
    )
    key = db.scalar(statement)
    if key is not None:
        audit(
            db,
            workspace,
            user,
            "workflow_queued",
            actor_type="automation",
            category="automation",
            status="pending",
            application="n8n" if trigger == "n8n" else "workflows",
            workflow_id=key,
            correlation_id=key,
            mode="local",
        )
    else:
        key = db.scalar(
            access(WorkflowRun, workspace, user)
            .with_only_columns(WorkflowRun.id)
            .where(
                WorkflowRun.kind == kind,
                WorkflowRun.run_key == run_key,
            )
        )
    return key


def minute(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(second=0, microsecond=0)


def queue_daily(db, workspace, user, zone, trigger, now, *, provider="mock"):
    day = str(now.astimezone(ZoneInfo(zone)).date())
    return queue(
        db,
        workspace,
        user,
        "daily",
        trigger,
        day,
        now,
        data={"day": day, "zone": zone},
        provider=provider,
    )


def briefing_response(
    db: Session,
    workspace: UUID,
    user: UUID,
    zone: str,
    now: datetime,
    *,
    model=None,
    provider="mock",
) -> str:
    key = queue_daily(db, workspace, user, zone, "manual", now, provider=provider)
    row = db.get(WorkflowRun, key)
    if row.status == "failed":
        return "The executive briefing failed. Open Workflows to retry it."
    if row.status != "completed":
        return "Your executive briefing is queued. Open Workflows to see its progress."
    verify_connections(db, row)
    if provider != "mock":
        return "Your connected executive briefing is ready in Workflows."
    result = row.result
    sections = [
        section["label"] + " · " + ", ".join(item["label"] for item in section["items"][:2])
        for section in result.get("sections", [])
        if section["items"]
    ]
    if model is not None and sections:
        try:
            picks = model.select_evidence(
                "Choose today’s executive briefing highlights.",
                sections,
                purpose="executive_briefing",
            )
            if picks:
                sections = [sections[index] for index in picks] + [
                    section for index, section in enumerate(sections) if index not in picks
                ]
        except HTTPException:
            pass
    summary = "\n".join(sections)[:1800] or "There are no scheduled items in this briefing."
    return result["title"] + "\n\n" + summary


def queue_prep(db, event, trigger, now):
    return queue(
        db,
        event.workspace_id,
        event.owner_id,
        "prep",
        trigger,
        f"{event.id}:{event.revision}",
        now,
        event.id,
        {"revision": event.revision},
    )


def queue_live_prep(db, workspace, user, trigger, now, provider):
    return queue(
        db,
        workspace,
        user,
        "prep",
        trigger,
        schedule_window(now).isoformat(),
        now,
        provider=provider,
    )


def queue_post(db, meeting, source, trigger, now, *, provider="mock"):
    return queue(
        db,
        meeting.workspace_id,
        meeting.owner_id,
        "post",
        trigger,
        str(source.id),
        now,
        source.id,
        {"meeting": str(meeting.id)},
        provider=provider,
    )


def queue_reminders(db, workspace, user, trigger, now, *, provider="mock", window=None):
    return queue(
        db,
        workspace,
        user,
        "reminders",
        trigger,
        (window or minute(now)).isoformat(),
        now,
        provider=provider,
    )


def post_source(db: Session, workspace: UUID, user: UUID, source_id: UUID):
    return db.execute(
        select(Meeting, MeetingSource)
        .join_from(MeetingSource, Meeting)
        .where(
            MeetingSource.id == source_id,
            Meeting.workspace_id == workspace,
            Meeting.owner_id == user,
        )
    ).one_or_none()


def notify(db, workspace, user, kind, key, title, target=None) -> int:
    return int(
        db.scalar(
            insert(WorkflowNotification)
            .values(
                id=uuid4(),
                workspace_id=workspace,
                owner_id=user,
                dedupe_key=key,
                kind=kind,
                title=title[:190],
                target_id=target,
            )
            .on_conflict_do_nothing(constraint="uq_workflow_notification_key")
            .returning(
                WorkflowNotification.id,
            )
        )
        is not None
    )


def reminder_candidates(
    db: Session, workspace: UUID, user: UUID, now: datetime, *, include_calendar=True
):
    active_task = exists().where(
        Task.id == Reminder.task_id,
        Task.workspace_id == workspace,
        Task.owner_id == user,
        Task.status == "completed",
    )
    reminders = db.scalars(
        access(Reminder, workspace, user)
        .where(
            Reminder.dismissed.is_(False),
            Reminder.due_at <= now,
            ~active_task,
        )
        .order_by(Reminder.due_at)
    )
    overdue = db.scalars(
        access(Task, workspace, user)
        .where(
            Task.status == "pending",
            Task.due_at <= now,
        )
        .order_by(Task.due_at)
    )
    events = (
        ()
        if not include_calendar
        else db.scalars(
            access(CalendarEvent, workspace, user)
            .where(
                CalendarEvent.cancelled.is_(False),
                CalendarEvent.all_day.is_(False),
                CalendarEvent.starts_at > now,
                CalendarEvent.starts_at <= now + LOOKAHEAD,
            )
            .order_by(CalendarEvent.starts_at)
        )
    )
    candidates = (
        [
            (
                "reminder",
                f"reminder:{row.id}:{row.due_at.isoformat()}",
                "Reminder · " + row.title,
                row.id,
            )
            for row in reminders
        ]
        + [
            (
                "overdue",
                f"task:{row.id}:{row.due_at.isoformat()}",
                "Overdue task · " + row.title,
                row.id,
            )
            for row in overdue
        ]
        + [
            (
                "upcoming",
                f"event:{row.id}:{row.starts_at.isoformat()}",
                "Upcoming meeting · " + row.title,
                row.id,
            )
            for row in events
        ]
    )
    if not candidates:
        return []
    delivered = set(
        db.scalars(
            access(WorkflowNotification, workspace, user)
            .with_only_columns(
                WorkflowNotification.dedupe_key,
            )
            .where(WorkflowNotification.dedupe_key.in_([item[1] for item in candidates]))
        )
    )
    return [item for item in candidates if item[1] not in delivered]


def scan_reminders(db: Session, workspace: UUID, user: UUID, now: datetime) -> int:
    return sum(
        notify(db, workspace, user, *item) for item in reminder_candidates(db, workspace, user, now)
    )


def step(db, run, name, status, now):
    row = db.get(WorkflowStep, (run.id, name))
    if row is None:
        db.add(WorkflowStep(run_id=run.id, name=name, status=status, updated_at=now))
    elif row.status != status:
        row.status, row.updated_at = status, now


def wait_for(run, state, now):
    run.status, run.next_at = state, now + timedelta(seconds=15)


def complete(run, result):
    run.status, run.error, run.result = "completed", None, result


def index_summary(
    db: Session,
    run: WorkflowRun,
    meeting: Meeting,
    source: MeetingSource,
    *,
    create: bool = True,
):
    workspace, user = scope(run)
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {
            "scope": f"knowledge-intake:{workspace}:{user}",
        },
    )
    document = db.scalar(
        access(KnowledgeDocument, workspace, user)
        .where(
            KnowledgeDocument.kind == "meeting_summary",
            KnowledgeDocument.origin_id == source.id,
            KnowledgeDocument.visibility == "private",
            KnowledgeDocument.state != "deleting",
        )
        .order_by(KnowledgeDocument.created_at)
        .limit(1)
    )
    if document is None and not create:
        raise WorkflowError(
            "The indexed meeting summary was removed. Import it again from Knowledge."
        )
    if document is None:
        document = KnowledgeDocument(
            workspace_id=workspace,
            owner_id=user,
            title=f"{meeting.title} · Meeting summary"[:180],
            kind="meeting_summary",
            origin_id=source.id,
            visibility="private",
            revision=1,
            state="queued",
        )
        db.add(document)
        db.flush()
    return document


def post_meeting(db, run, now):
    workspace, user = scope(run)
    loaded = post_source(db, workspace, user, run.target_id)
    if not loaded:
        raise WorkflowError("The meeting source is no longer available.")
    meeting, source = loaded
    if source.state == "failed":
        raise WorkflowError("Retry the failed source from Meetings before resuming this run.")
    if source.state != "ready":
        step(db, run, "source", "waiting", now)
        wait_for(run, "waiting_source", now)
        return
    step(db, run, "source", "completed", now)
    actions = list(
        db.scalars(
            select(MeetingAction)
            .where(
                MeetingAction.source_id == source.id,
            )
            .order_by(MeetingAction.line)
        )
    )
    if any(action.status == "pending" for action in actions):
        step(db, run, "review", "waiting", now)
        notify(
            db,
            workspace,
            user,
            "meeting_review",
            f"review:{run.id}",
            "Review meeting actions · " + meeting.title,
            run.id,
        )
        wait_for(run, "waiting_review", now)
        return
    step(db, run, "review", "completed", now)

    prior = run.result
    if prior.get("knowledge_id"):
        document = db.get(KnowledgeDocument, UUID(prior["knowledge_id"]))
        if not document or document.state == "deleting":
            document = index_summary(db, run, meeting, source, create=False)
            run.result = {**prior, "knowledge_id": str(document.id)}
    else:
        document = index_summary(db, run, meeting, source)
        approved = []
        for action in actions:
            if action.status == "converted" and action.decision:
                approved.append(action.decision["title"])
        body = "Meeting follow-up\n\n" + (
            "Reviewed actions:\n" + "\n".join("- " + title for title in approved[:16])
            if approved
            else "The meeting review recorded no approved follow-up tasks."
        )
        run.result = {
            "meeting_id": str(meeting.id),
            "title": meeting.title,
            "knowledge_id": str(document.id),
            "approved": len(approved),
            "reminders": sum(action.reminder_id is not None for action in actions),
            "draft": {"subject": ("Follow-up: " + meeting.title)[:160], "body": body},
        }
        step(db, run, "draft", "completed", now)
        audit(
            db,
            run.workspace_id,
            run.owner_id,
            "email_draft_generated",
            actor_type="automation",
            category="email",
            status="completed",
            application={"google": "gmail", "microsoft": "outlook"}.get(
                run.data.get("provider"), "mock_mail"
            ),
            mode="local" if run.data.get("provider") else "mock",
            workflow_id=run.id,
            correlation_id=run.id,
        )
    if document.state == "failed":
        step(db, run, "index", "failed", now)
        run.status, run.error = "failed", "Re-index the meeting summary from Knowledge, then retry."
    elif document.state != "ready":
        step(db, run, "index", "waiting", now)
        wait_for(run, "waiting_index", now)
    else:
        step(db, run, "index", "completed", now)
        complete(run, run.result)


def workflow_activity(db, row, action, status, *, actor_type="automation"):
    audit(
        db,
        row.workspace_id,
        row.owner_id,
        action,
        actor_type=actor_type,
        category="automation",
        status=status,
        application="n8n" if row.trigger == "n8n" else "workflows",
        mode="local",
        workflow_id=row.id,
        correlation_id=row.id,
        error_code={"denied": "access_denied", "failed": "processing_failed"}.get(status),
    )


class WorkflowProcessor:
    def __init__(self, engine: Engine, knowledge: KnowledgeService, providers=None):
        self.engine = engine
        self.knowledge = knowledge
        self.providers = providers

    def schedule(self, db: Session, tick: WorkflowTick, now: datetime):
        members = db.execute(
            select(WorkspaceMembership, User).join(
                User,
                User.id == WorkspaceMembership.user_id,
            )
        )
        for member, user in members:
            workspace, actor = member.workspace_id, user.id
            provider = self.providers.settings.workflow_provider if self.providers else "mock"
            if not permitted(db, workspace, actor, workflow_keys(tick.kind, provider)):
                continue
            connections = {}
            if provider != "mock":
                if not self.providers.configured(provider):
                    continue
                try:
                    connections = workflow_connections(db, workspace, actor, tick.kind, provider)
                except HTTPException:
                    continue
            if tick.kind == "daily" and now.astimezone(ZoneInfo(user.timezone)).hour >= 8:
                queue_daily(db, workspace, actor, user.timezone, "n8n", now, provider=provider)
            if tick.kind == "prep" and provider != "mock":
                queue_live_prep(db, workspace, actor, "n8n", now, provider)
            if tick.kind == "prep" and provider == "mock":
                events = db.scalars(
                    access(CalendarEvent, workspace, actor).where(
                        CalendarEvent.cancelled.is_(False),
                        CalendarEvent.all_day.is_(False),
                        CalendarEvent.starts_at > now,
                        CalendarEvent.starts_at <= now + LOOKAHEAD,
                    )
                )
                for event in events:
                    queue_prep(db, event, "n8n", now)
            if tick.kind == "post":
                sources = db.execute(
                    select(Meeting, MeetingSource)
                    .join_from(MeetingSource, Meeting)
                    .where(
                        Meeting.workspace_id == workspace,
                        Meeting.owner_id == actor,
                        ~exists().where(
                            and_(
                                WorkflowRun.workspace_id == workspace,
                                WorkflowRun.owner_id == actor,
                                WorkflowRun.kind == "post",
                                WorkflowRun.target_id == MeetingSource.id,
                                WorkflowRun.run_key
                                == run_prefix(provider, connections)
                                + MeetingSource.id.cast(String),
                            )
                        ),
                    )
                    .order_by(MeetingSource.created_at)
                    .limit(20)
                )
                for meeting, source in sources:
                    queue_post(db, meeting, source, "n8n", now, provider=provider)
            if tick.kind == "reminders":
                # Only create a scheduled scan when it can deliver a new notification.
                # The notification constraint remains the authority on delivery deduplication.
                if provider == "mock":
                    if reminder_candidates(db, workspace, actor, now):
                        queue_reminders(db, workspace, actor, "n8n", now)
                else:
                    queue_reminders(
                        db,
                        workspace,
                        actor,
                        "n8n",
                        now,
                        provider=provider,
                        window=schedule_window(now),
                    )

    def process_ticks(self, now: datetime):
        with Session(self.engine) as db:
            rows = list(
                db.scalars(
                    select(WorkflowTick)
                    .where(
                        WorkflowTick.processed_at.is_(None),
                        WorkflowTick.bucket <= now,
                    )
                    .order_by(WorkflowTick.bucket, WorkflowTick.kind)
                    .limit(16)
                    .with_for_update(skip_locked=True)
                )
            )
            # Coalesce old ticks of the same kind after downtime.
            handled = set()
            for row in rows:
                try:
                    with db.begin_nested():
                        if row.kind not in handled:
                            self.schedule(db, row, now)
                        row.processed_at, row.error = now, None
                    handled.add(row.kind)
                except Exception as exc:
                    row.attempts += 1
                    row.error = "Schedule tick could not be processed."
                    logger.warning("Workflow tick %s failed (%s)", row.kind, type(exc).__name__)
                    if row.attempts >= 3:
                        row.processed_at = now
            db.commit()

    def process_run(self, db: Session, row: WorkflowRun, now: datetime):
        workspace, user = scope(row)
        guard(db, workspace)
        provider = row.data.get("provider", "mock")
        keys = workflow_keys(row.kind, provider)
        current = versions(db, workspace, user, keys)
        if len(current) != len(keys) or not verify_version(current, row.data.get("_permissions")):
            raise WorkflowDenied("The workflow requires current workspace capability permissions.")
        if provider != "mock":
            verify_connections(db, row, lock=True)
            if self.providers is None or not self.providers.configured(provider):
                raise WorkflowError(
                    "The workflow provider is unavailable. Check configuration and retry."
                )
            if row.kind != "post":
                self.process_live(db, row, now, provider)
                return
        if row.kind == "daily":
            day = date.fromisoformat(row.data["day"])
            sections = daily_sections(db, workspace, user, day, row.data["zone"], now)
            step(db, row, "briefing", "completed", now)
            complete(row, {"title": f"Executive briefing · {day:%d %b %Y}", "sections": sections})
        elif row.kind == "prep":
            event = db.scalar(
                access(CalendarEvent, workspace, user).where(CalendarEvent.id == row.target_id)
            )
            if not event or event.cancelled or event.revision != row.data["revision"]:
                raise WorkflowError("The calendar event changed. Request a new preparation run.")
            answer = self.knowledge.ask(db, workspace, user, event.title)
            audit(
                db,
                workspace,
                user,
                "knowledge_retrieved",
                actor_type="automation",
                application="knowledge",
                mode="local",
                workflow_id=row.id,
                correlation_id=row.id,
                permission="knowledge",
            )
            citations = [
                {
                    "chunk_id": str(item.chunk_id),
                    "excerpt_start": item.excerpt_start,
                    "excerpt_end": item.excerpt_end,
                }
                for item in answer.citations
            ]
            step(db, row, "briefing", "completed", now)
            complete(
                row, {"title": f"Meeting preparation · {event.title}", "references": citations}
            )
        elif row.kind == "post":
            post_meeting(db, row, now)
        else:
            count = scan_reminders(db, workspace, user, now)
            if count:
                audit(
                    db,
                    workspace,
                    user,
                    "reminder_notifications_generated",
                    actor_type="automation",
                    category="reminders",
                    status="completed",
                    application="reminders",
                    mode="local",
                    workflow_id=row.id,
                    correlation_id=row.id,
                    permission="automation",
                )
            step(db, row, "notifications", "completed", now)
            complete(row, {"title": "Reminder scan", "delivered": count})

    def process_live(self, db, row, now, provider):
        workspace, user = scope(row)
        actor = db.get(User, user)
        timezone = row.data.get("zone", actor.timezone)
        day = date.fromisoformat(row.data["day"]) if row.kind == "daily" else None
        start, end = interval(day, timezone) if day else live_window(now)
        events = read_live(
            db,
            self.providers,
            workspace,
            user,
            provider,
            "calendar",
            lambda adapters, token: live_calendar(adapters, provider, token, start, end, timezone),
            workflow_id=row.id,
        )
        if row.kind == "reminders":
            candidates = reminder_candidates(db, workspace, user, now, include_calendar=False)
            count = sum(notify(db, workspace, user, *item) for item in candidates)
            for event in events:
                if event.all_day or not now < event.starts_at <= end:
                    continue
                fingerprint = sha256(
                    f"{row.data['connections']['calendar']}:{event.id}:{event.starts_at.astimezone(UTC).isoformat()}".encode()
                ).hexdigest()
                count += notify(
                    db,
                    workspace,
                    user,
                    "upcoming",
                    f"live-event:{fingerprint}",
                    "Upcoming meeting · Connected calendar",
                )
            if count:
                audit(
                    db,
                    workspace,
                    user,
                    "reminder_notifications_generated",
                    actor_type="automation",
                    application="reminders",
                    category="reminders",
                    workflow_id=row.id,
                    correlation_id=row.id,
                )
            step(db, row, "notifications", "completed", now)
            complete(row, {"title": "Reminder scan", "delivered": count})
            return

        if row.kind == "prep":
            events = [event for event in events if not event.all_day and event.starts_at > now]
            if not events:
                step(db, row, "briefing", "completed", now)
                complete(row, {"title": "Meeting preparation", "sections": []})
                return
        query = "is:important in:inbox" if provider == "google" else "importance:high"
        if row.kind == "prep":
            # Search with bounded words and omit provider query operators.
            query = " ".join(
                "".join(char if char.isalnum() else " " for char in events[0].title).split()[:6]
            )[:140]
            if not query:
                query = None
        mail = read_live(
            db,
            self.providers,
            workspace,
            user,
            provider,
            "inbox",
            lambda adapters, token: adapters.inbox(provider, token, query),
            workflow_id=row.id,
        )
        if row.kind == "daily":
            sections = daily_sections(
                db, workspace, user, day, timezone, now, live={"calendar": events, "inbox": mail}
            )
            complete(row, {"title": f"Executive briefing · {day:%d %b %Y}", "sections": sections})
        else:
            event = events[0]
            answer = self.knowledge.ask(db, workspace, user, event.title)
            audit(
                db,
                workspace,
                user,
                "knowledge_retrieved",
                actor_type="automation",
                application="knowledge",
                mode="local",
                permission="knowledge",
                workflow_id=row.id,
                correlation_id=row.id,
            )
            references = [
                {
                    "chunk_id": str(c.chunk_id),
                    "excerpt_start": c.excerpt_start,
                    "excerpt_end": c.excerpt_end,
                }
                for c in answer.citations
            ]
            event_data = {
                "title": event.title,
                "attendees": event.attendees,
                "starts_at": event.starts_at.isoformat(),
                "all_day": event.all_day,
            }
            complete(
                row,
                {
                    "title": "Meeting preparation",
                    "event": event_data,
                    "mail": mail_metadata(mail),
                    "references": references,
                },
            )
        step(db, row, "briefing", "completed", now)

    def pending(self, now: datetime | None = None):
        now = now or datetime.now(UTC)
        self.process_ticks(now)
        for _ in range(24):
            with Session(self.engine) as db:
                row = db.scalar(
                    select(WorkflowRun)
                    .where(
                        WorkflowRun.status.in_(ACTIVE),
                        WorkflowRun.next_at <= now,
                    )
                    .order_by(WorkflowRun.next_at, WorkflowRun.created_at, WorkflowRun.id)
                    .with_for_update(skip_locked=True)
                    .limit(1)
                )
                if row is None:
                    return
                row.updated_at = now
                if row.status == "queued":
                    row.attempts += 1
                outcome = None
                try:
                    with db.begin_nested():
                        self.process_run(db, row, now)
                        if row.status == "completed" and db.get(
                            WorkflowStep, (row.id, "execution")
                        ):
                            step(db, row, "execution", "completed", now)
                        if row.status in {"completed", "failed"}:
                            outcome = row.status
                except Exception as exc:
                    row.status, row.updated_at = "failed", now
                    if isinstance(exc, HTTPException):
                        row.error = str(exc.detail)[:200]
                    elif isinstance(exc, WorkflowError | WorkflowDenied | KnowledgeError):
                        row.error = str(exc)[:200]
                    else:
                        row.error = "The local workflow failed. Check services and retry."
                    step(db, row, "execution", "failed", now)
                    logger.warning("Workflow run %s failed (%s)", row.id, type(exc).__name__)
                    outcome = (
                        "denied"
                        if isinstance(exc, WorkflowDenied)
                        or isinstance(exc, HTTPException)
                        and (exc.status_code == 403 or getattr(exc, "provider_status", None) == 403)
                        else "failed"
                    )
                if outcome:
                    workflow_activity(db, row, "workflow_executed", outcome)
                db.commit()
