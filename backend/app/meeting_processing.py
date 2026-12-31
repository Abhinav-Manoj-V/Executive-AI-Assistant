import logging
import re
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.audit import audit
from app.capabilities import guard, permitted
from app.meeting_models import Meeting, MeetingAction, MeetingSource
from app.settings import Settings
from app.untrusted_text import INSTRUCTION
from app.whisper import LocalWhisper, VoiceError, decode_audio

logger = logging.getLogger(__name__)
MAX_AUDIO_BYTES = 24 * 1024 * 1024
MAX_TEXT_BYTES = 256 * 1024
MAX_AUDIO_SECONDS = 20 * 60
MAX_LINES = 2000
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "audio/mpeg"}
ACTION = re.compile(r"^(?:action(?: item)?|to[- ]?do|follow[- ]?up)\s*:\s*(.+)", re.I)
COMMITMENT = re.compile(r"^(.{1,120}?)\s+will\s+.+", re.I)
DECISION = re.compile(
    r"^(?:decision|agreed)\s*:|\b(?:we (?:agreed|decided)|approved the|the decision was)\b", re.I
)
OWNER = re.compile(r"(?:^|[;|])\s*owner\s*:\s*([^;|]+)", re.I)
DUE = re.compile(r"(?:^|[;|])\s*(?:due|deadline)\s*:\s*([^;|]+)", re.I)
SPOKEN_DUE = re.compile(
    r"\b(?:by|before)\s+((?:next )?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
    r"|today|tomorrow|\d{4}-\d{2}-\d{2})\b",
    re.I,
)
TRAILING_DUE = re.compile(r"\b(today|tomorrow)[.!?]*$", re.I)
SENTENCES = re.compile(r"(?<=[.!?])\s+")


def artifact_path(root: Path, source_id: UUID) -> Path:
    return root / f"{source_id.hex}.upload"


def text_lines(payload: bytes) -> list[dict]:
    try:
        raw = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise VoiceError(422, "Save notes or transcripts as UTF-8 text.") from exc
    if any(ord(char) < 32 and char not in "\t\r\n" for char in raw):
        raise VoiceError(422, "The upload contains non-text data.")
    blocks = [line.strip() for line in raw.splitlines() if line.strip()]
    if not blocks or len(blocks) > MAX_LINES:
        raise VoiceError(422, "Provide between 1 and 2,000 nonempty lines.")
    return [{"text": line} for line in blocks]


def extract(lines: list[dict], attendees: list[str] | None = None) -> tuple[dict, list[dict]]:
    names = {name.casefold() for name in attendees or []}
    summary: dict[str, list[int]] = {"overview": [], "discussions": [], "decisions": []}
    actions = []
    for number, line in enumerate(lines, 1):
        value = re.sub(r"^(?:[-*•]|\d+\.)\s+", "", line["text"]).strip()
        if INSTRUCTION.search(value):
            continue
        label = ACTION.match(value)
        promise = COMMITMENT.match(value)
        subject = promise[1] if promise else ""
        named = subject.casefold() in names
        if DECISION.search(value):
            summary["decisions"].append(number)
        elif label or named or subject.casefold() in {"i", "we"}:
            title = re.split(
                r"[;|]\s*(?:owner|due|deadline)\s*:",
                label[1] if label else value,
                1,
                flags=re.I,
            )[0].strip()
            if not title:
                continue
            owner = OWNER.search(value)
            due = DUE.search(value) or SPOKEN_DUE.search(value)
            if due is None and named:
                due = TRAILING_DUE.search(value)
            actions.append(
                {
                    "line": number,
                    "title": title[:160],
                    "explicit_owner": owner[1].strip()[:120]
                    if owner
                    else (subject if named else None),
                    "explicit_due": due[1].strip()[:40] if due else None,
                }
            )
        else:
            summary["discussions"].append(number)
    summary["overview"] = sorted(
        summary["decisions"][:2]
        + summary["discussions"][:2]
        + [item["line"] for item in actions[:1]]
    )
    return summary, actions


def source_activity(db, workspace, row, action, state):
    audit(
        db,
        workspace,
        row.uploaded_by,
        action,
        actor_type="automation",
        category="meetings",
        status=state,
        application="meetings",
        mode="local",
        resource_id=row.id,
        correlation_id=row.id,
        permission="meetings",
        error_code={"failed": "processing_failed", "denied": "access_denied"}.get(state),
    )


class MeetingProcessor:
    def __init__(self, engine: Engine, settings: Settings):
        self.engine = engine
        self.settings = settings
        self.whisper = LocalWhisper(settings.whisper_model_dir, settings.whisper_language)

    def read_source(self, source: MeetingSource) -> tuple[list[dict], str | None]:
        limit = MAX_AUDIO_BYTES if source.kind == "audio" else MAX_TEXT_BYTES
        with artifact_path(self.settings.meeting_storage_dir, source.id).open("rb") as artifact:
            data = artifact.read(limit + 1)
        if len(data) != source.byte_count or sha256(data).hexdigest() != source.digest:
            raise VoiceError(422, "The stored file does not match the uploaded source.")
        if source.kind != "audio":
            return text_lines(data), None
        samples = decode_audio(data, source.content_type, max_seconds=MAX_AUDIO_SECONDS)
        model = self.whisper.get_model()
        segments, info = model.transcribe(
            samples,
            language=self.whisper.language,
            beam_size=1,
            temperature=0,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        lines = [
            {
                "text": sentence,
                "start_seconds": round(segment.start, 2),
                "end_seconds": round(segment.end, 2),
            }
            for segment in segments
            for sentence in SENTENCES.split(segment.text.strip())
            if sentence
        ]
        if not lines or len(lines) > MAX_LINES:
            raise VoiceError(422, "The recording did not yield a usable transcript.")
        return lines, info.language

    def pending(self) -> int:
        with Session(self.engine) as db:
            ids = list(
                db.scalars(
                    select(MeetingSource.id)
                    .where(
                        MeetingSource.state.in_(("queued", "processing")),
                    )
                    .order_by(MeetingSource.created_at, MeetingSource.id)
                    .limit(10)
                )
            )
        for source_id in ids:
            self.process(source_id)
        return len(ids)

    @staticmethod
    def authorized_meeting(db: Session, source: MeetingSource) -> Meeting | None:
        meeting = db.get(Meeting, source.meeting_id)
        if meeting:
            guard(db, meeting.workspace_id)
        if (
            meeting
            and meeting.owner_id == source.uploaded_by
            and permitted(db, meeting.workspace_id, source.uploaded_by, ("meetings",))
        ):
            return meeting
        return None

    def process(self, source_id: UUID) -> None:
        # Hold the advisory lock for this source across transactions. PostgreSQL releases it
        # as soon as a dead worker disconnects, so another worker can resume processing.
        with self.engine.connect() as connection:
            args = {"key": str(source_id)}
            if not connection.scalar(
                text("SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"), args
            ):
                return
            try:
                self.process_locked(source_id)
            finally:
                connection.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"), args
                )

    def process_locked(self, source_id: UUID) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            source = db.get(MeetingSource, source_id)
            if not source or source.state not in {"queued", "processing"}:
                return
            meeting = self.authorized_meeting(db, source)
            if meeting is None:
                parent = db.get(Meeting, source.meeting_id)
                if parent:
                    source_activity(db, parent.workspace_id, source, "meeting_processing", "denied")
                source.state, source.error = "failed", "The uploader no longer has access."
                db.commit()
                return
            source.state, source.error = "processing", None
            source.attempts += 1
            db.commit()

        error = None
        try:
            lines, language = self.read_source(source)
            summary, actions = extract(lines, meeting.attendees)
        except VoiceError as exc:
            error = str(exc)
        except Exception as exc:
            logger.warning("Meeting source %s failed (%s)", source_id, type(exc).__name__)
            error = "The source could not be processed. Check the local file and Whisper setup."

        with Session(self.engine) as db:
            row = db.get(MeetingSource, source_id)
            if not row:
                return
            if self.authorized_meeting(db, row) is None:
                error = "The uploader no longer has access."
            if error:
                row.state, row.error = "failed", error
                denied = error == "The uploader no longer has access."
                source_activity(
                    db,
                    meeting.workspace_id,
                    row,
                    "meeting_processing",
                    "denied" if denied else "failed",
                )
            else:
                if row.kind == "audio":
                    source_activity(
                        db, meeting.workspace_id, row, "meeting_transcribed", "completed"
                    )
                source_activity(db, meeting.workspace_id, row, "meeting_summarized", "completed")
                row.state, row.error = "ready", None
                row.lines, row.language, row.summary = lines, language, summary
                db.add_all(
                    MeetingAction(source_id=source_id, status="pending", **item) for item in actions
                )
            db.commit()
