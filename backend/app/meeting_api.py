import asyncio
import hashlib
import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.approvals import create_approval, validate_action
from app.assistant_schemas import approval_card
from app.capabilities import action_keys, require
from app.identity_api import CurrentIdentity, Db, Identity, audit, resolve_identity, same_origin
from app.meeting_models import Meeting, MeetingAction, MeetingSource
from app.meeting_processing import (
    AUDIO_TYPES,
    MAX_AUDIO_BYTES,
    MAX_TEXT_BYTES,
    artifact_path,
    text_lines,
)
from app.meeting_schemas import (
    ActionCard,
    MeetingCard,
    MeetingDetail,
    MeetingEdit,
    MeetingInput,
    ReviewInput,
    SourceCard,
    SourceKind,
)
from app.productivity_models import Task
from app.productivity_schemas import EditMeeting, ReminderInput, TaskInput
from app.productivity_service import save_reminder, save_task
from app.whisper import VoiceError, signature_matches

router = APIRouter(prefix="/api/v1/meetings")
mutation = [Depends(same_origin)]


def visible(identity: Identity):
    return (
        Meeting.workspace_id == identity.workspace.id,
        or_(Meeting.owner_id == identity.user.id, Meeting.visibility == "workspace"),
    )


def get_meeting(db: Session, identity: Identity, key: UUID, *, write: bool = False) -> Meeting:
    query = select(Meeting).where(Meeting.id == key, *visible(identity))
    if write:
        query = query.where(Meeting.owner_id == identity.user.id).with_for_update(of=Meeting)
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, "Meeting unavailable.")
    return row


def meeting_card(row: Meeting, identity: Identity) -> MeetingCard:
    return MeetingCard(
        id=row.id,
        title=row.title,
        held_at=row.held_at,
        series=row.series,
        attendees=row.attendees,
        visibility=row.visibility,
        revision=row.revision,
        can_edit=row.owner_id == identity.user.id,
    )


def action_card(row: MeetingAction, task_status: str | None = None) -> ActionCard:
    return ActionCard.model_validate(
        {
            "id": row.id,
            "title": row.title,
            "line": row.line,
            "explicit_owner": row.explicit_owner,
            "explicit_due": row.explicit_due,
            "status": row.status,
            "task_status": task_status,
            "task_id": row.task_id,
            "reminder_id": row.reminder_id,
        }
    )


def source_card(source: MeetingSource, items: list[ActionCard]) -> SourceCard:
    return SourceCard(
        id=source.id,
        kind=source.kind,
        byte_count=source.byte_count,
        created_at=source.created_at,
        consent_at=source.consent_at,
        state=source.state,
        error=source.error,
        language=source.language,
        lines=source.lines,
        summary=source.summary,
        actions=items,
    )


@router.get("")
def history(
    db: Db,
    identity: CurrentIdentity,
    q: str = Query(default="", max_length=160),
    before: datetime | None = None,
) -> list[MeetingCard]:
    query = select(Meeting).where(*visible(identity))
    if q.strip():
        query = query.where(
            or_(
                Meeting.title.icontains(q.strip(), autoescape=True),
                Meeting.series.icontains(q.strip(), autoescape=True),
            )
        )
    if before:
        if before.utcoffset() is None:
            raise HTTPException(422, "History cutoff must include a time zone.")
        query = query.where(Meeting.held_at < before)
    return [
        meeting_card(row, identity)
        for row in db.scalars(query.order_by(Meeting.held_at.desc(), Meeting.id.desc()).limit(100))
    ]


@router.post("", dependencies=mutation, status_code=201)
def create(data: MeetingInput, db: Db, identity: CurrentIdentity) -> MeetingCard:
    if identity.workspace.owner_id is not None and data.visibility == "workspace":
        raise HTTPException(403, "Create the meeting privately, then request a sharing approval.")
    row = Meeting(
        **data.model_dump(exclude={"visibility"}),
        workspace_id=identity.workspace.id,
        owner_id=identity.user.id,
        visibility=data.visibility
        or (
            "private"
            if identity.workspace.owner_id is not None
            else identity.workspace.meeting_visibility
        ),
        revision=1,
    )
    db.add(row)
    db.flush()
    audit(
        db,
        row.workspace_id,
        row.owner_id,
        "meeting_created",
        application="meetings",
        resource_id=row.id,
        mode="local",
    )
    card = meeting_card(row, identity)
    db.commit()
    return card


@router.post("/{key}", dependencies=mutation, status_code=202)
def edit(key: UUID, data: MeetingEdit, db: Db, identity: CurrentIdentity):
    action = EditMeeting(action="edit_meeting", meeting_id=key, **data.model_dump())
    require(db, identity, action_keys(action), "Prepare the meeting change for review.")
    proposal = create_approval(db, identity, validate_action(db, identity, action))
    db.commit()
    return approval_card(proposal)


@router.get("/{key}")
def detail(key: UUID, db: Db, identity: CurrentIdentity) -> MeetingDetail:
    row = get_meeting(db, identity, key)
    require(db, identity, ("meetings",), "Read meeting records and processed sources.")
    card = meeting_card(row, identity)
    sources = list(
        db.scalars(
            select(MeetingSource)
            .where(
                MeetingSource.meeting_id == row.id,
            )
            .order_by(MeetingSource.created_at.desc(), MeetingSource.id.desc())
        )
    )
    actions: dict[UUID, list[ActionCard]] = {}
    ready = [source.id for source in sources if source.state == "ready"]
    if ready:
        # Task/reminder links remain private even when the meeting itself is shared.
        rows = db.execute(
            select(MeetingAction, Task.status)
            .outerjoin(
                Task,
                (Task.id == MeetingAction.task_id)
                & (Task.owner_id == identity.user.id)
                & (Task.workspace_id == identity.workspace.id),
            )
            .where(MeetingAction.source_id.in_(ready))
            .order_by(MeetingAction.line)
        )
        for item, task_status in rows:
            action = action_card(item, task_status)
            if not card.can_edit:
                action.task_id = action.reminder_id = None
            actions.setdefault(item.source_id, []).append(action)
    return MeetingDetail(
        **card.model_dump(),
        sources=[source_card(source, actions.get(source.id, [])) for source in sources],
    )


def save_source(
    request: Request, key: UUID, kind: SourceKind, content_type: str, consent: bool, data: bytes
):
    with Session(request.app.state.engine) as db:
        identity = resolve_identity(request, db, lock=True)
        require(
            db,
            identity,
            ("meetings",),
            "Process the meeting source for transcription or extraction.",
        )
        row = get_meeting(db, identity, key, write=True)
        if row.visibility == "workspace" and identity.workspace.owner_id is not None:
            raise HTTPException(409, "Make the meeting private before adding confidential sources.")
        digest = hashlib.sha256(data).hexdigest()
        previous = db.scalar(
            select(MeetingSource).where(
                MeetingSource.meeting_id == row.id,
                MeetingSource.digest == digest,
            )
        )
        if previous:
            if previous.kind != kind or previous.content_type != content_type:
                raise HTTPException(
                    409, "This file was already uploaded as a different source type."
                )
            return {"id": previous.id, "state": previous.state}
        count = db.scalar(
            select(func.count()).select_from(MeetingSource).where(MeetingSource.meeting_id == key)
        )
        if count >= 20:
            raise HTTPException(409, "This meeting already has 20 source files.")
        source = MeetingSource(
            id=uuid4(),
            meeting_id=row.id,
            kind=kind,
            content_type=content_type,
            digest=digest,
            byte_count=len(data),
            uploaded_by=identity.user.id,
            consent_at=datetime.now(UTC) if consent and kind == "audio" else None,
            state="queued",
            attempts=0,
        )
        root = request.app.state.settings.meeting_storage_dir
        target = artifact_path(root, source.id)
        temporary = target.with_suffix(".tmp")
        try:
            root.mkdir(parents=True, exist_ok=True)
            with temporary.open("xb") as artifact:
                artifact.write(data)
                artifact.flush()
                os.fsync(artifact.fileno())
            temporary.replace(target)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise HTTPException(503, "Local meeting storage is unavailable.") from exc
        db.add(source)
        audit(db, row.workspace_id, row.owner_id, "meeting_source_uploaded")
        # Leave the file in place if commit's outcome is unknown. It has no public path.
        db.commit()
        return {"id": source.id, "state": source.state}


def authorize_upload(key: UUID, request: Request, db: Db):
    identity = resolve_identity(request, db, lock=False)
    meeting = get_meeting(db, identity, key)
    if meeting.owner_id != identity.user.id:
        raise HTTPException(404, "Meeting unavailable.")
    require(db, identity, ("meetings",), "Upload a meeting source for processing.")
    db.close()


@router.post(
    "/{key}/sources",
    dependencies=[Depends(same_origin), Depends(authorize_upload)],
    status_code=202,
)
async def upload(key: UUID, kind: SourceKind, request: Request, consent: bool = False):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    limit = MAX_AUDIO_BYTES if kind == "audio" else MAX_TEXT_BYTES
    accepted = AUDIO_TYPES if kind == "audio" else {"text/plain"}
    if content_type not in accepted:
        raise HTTPException(
            415, "Use a supported audio file or UTF-8 text for notes and transcripts."
        )
    if kind == "audio" and not consent:
        raise HTTPException(422, "Confirm consent from all participants before uploading audio.")
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > limit):
        raise HTTPException(413, "The recording or transcript exceeds its upload limit.")
    buffer = bytearray()
    try:
        async with asyncio.timeout(25):
            async for chunk in request.stream():
                if len(buffer) + len(chunk) > limit:
                    raise HTTPException(
                        413, "The recording or transcript exceeds its upload limit."
                    )
                buffer.extend(chunk)
    except ClientDisconnect as exc:
        raise HTTPException(400, "The upload was interrupted.") from exc
    except TimeoutError as exc:
        raise HTTPException(408, "The upload timed out.") from exc
    if not buffer:
        raise HTTPException(422, "Choose a nonempty source.")
    data = bytes(buffer)
    if kind == "audio" and not signature_matches(data, content_type):
        raise HTTPException(422, "The file does not match its audio format.")
    if kind != "audio":
        try:
            text_lines(data)
        except VoiceError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
    return await run_in_threadpool(save_source, request, key, kind, content_type, consent, data)


@router.post("/{key}/sources/{source_id}/retry", dependencies=mutation, status_code=202)
def retry(key: UUID, source_id: UUID, db: Db, identity: CurrentIdentity):
    require(db, identity, ("meetings",), "Retry meeting intelligence processing.")
    get_meeting(db, identity, key, write=True)
    row = db.scalar(
        select(MeetingSource)
        .where(
            MeetingSource.id == source_id,
            MeetingSource.meeting_id == key,
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Source unavailable.")
    if row.state == "failed":
        row.state, row.error = "queued", None
    elif row.state != "queued":
        raise HTTPException(409, "Only failed uploads can be retried.")
    result = {"id": row.id, "state": row.state}
    db.commit()
    return result


@router.post("/{key}/actions/{action_id}", dependencies=mutation)
def review(
    key: UUID, action_id: UUID, data: ReviewInput, db: Db, identity: CurrentIdentity
) -> ActionCard:
    if data.decision == "approve":
        require(
            db, identity, ("meetings", "tasks"), "Convert the reviewed meeting action into a task."
        )
    meeting = get_meeting(db, identity, key, write=True)
    row = db.scalar(
        select(MeetingAction)
        .join(MeetingSource)
        .where(
            MeetingAction.id == action_id,
            MeetingSource.meeting_id == key,
            MeetingSource.state == "ready",
        )
        .with_for_update(of=MeetingAction)
    )
    if not row:
        raise HTTPException(404, "Action unavailable.")
    decision = data.model_dump(mode="json")
    if row.status != "pending":
        if row.decision != decision:
            raise HTTPException(409, "This action has already been reviewed.")
        task = db.get(Task, row.task_id) if row.task_id else None
        return action_card(row, task.status if task else None)
    task_status = None
    if data.decision == "approve":
        if data.remind_at and (
            data.remind_at <= datetime.now(UTC) or (data.due_at and data.remind_at > data.due_at)
        ):
            raise HTTPException(
                422, "The reminder must be in the future and on or before the task deadline."
            )
        task = save_task(db, identity, TaskInput(title=data.title, due_at=data.due_at))
        db.flush()
        audit(
            db,
            meeting.workspace_id,
            identity.user.id,
            "task_created",
            category="tasks",
            status="completed",
            application="tasks",
            resource_id=task.id,
            mode="local",
            permission="tasks",
        )
        if data.remind_at:
            reminder = save_reminder(
                db,
                identity,
                ReminderInput(
                    title=data.title,
                    due_at=data.remind_at,
                    task_id=task.id,
                ),
            )
            db.flush()
            row.reminder_id = reminder.id
            audit(
                db,
                meeting.workspace_id,
                identity.user.id,
                "reminder_created",
                category="reminders",
                status="completed",
                application="reminders",
                resource_id=reminder.id,
                mode="local",
                permission="tasks",
            )
        row.task_id, row.status, task_status = task.id, "converted", task.status
    else:
        row.status = "rejected"
    row.decision = decision
    audit(
        db,
        meeting.workspace_id,
        identity.user.id,
        f"meeting_action_{row.status}",
        application="meetings",
        resource_id=row.id,
        mode="local",
    )
    card = action_card(row, task_status)
    db.commit()
    return card
