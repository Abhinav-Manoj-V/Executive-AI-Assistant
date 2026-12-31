from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.productivity_models import Base, Owned


class Meeting(Owned, Base):
    __tablename__ = "meetings"
    __table_args__ = (
        CheckConstraint("visibility IN ('private', 'workspace')", name="ck_meeting_visibility"),
        Index("ix_meetings_workspace_date", "workspace_id", "held_at"),
    )

    title: Mapped[str] = mapped_column(String(160))
    held_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    series: Mapped[str | None] = mapped_column(String(120))
    attendees: Mapped[list[str]] = mapped_column(JSONB)
    visibility: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer)


class MeetingSource(Base):
    __tablename__ = "meeting_sources"
    __table_args__ = (
        UniqueConstraint("meeting_id", "digest", name="uq_meeting_source_digest"),
        CheckConstraint("kind IN ('notes', 'transcript', 'audio')", name="ck_meeting_source_kind"),
        CheckConstraint(
            "state IN ('queued', 'processing', 'ready', 'failed')", name="ck_meeting_source_state"
        ),
        CheckConstraint(
            "kind <> 'audio' OR consent_at IS NOT NULL", name="ck_meeting_audio_consent"
        ),
        Index("ix_meeting_sources_meeting", "meeting_id", "created_at"),
        Index("ix_meeting_sources_work", "state", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    meeting_id: Mapped[UUID] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    content_type: Mapped[str] = mapped_column(String(32))
    digest: Mapped[str] = mapped_column(String(64))
    byte_count: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    state: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(250))
    language: Mapped[str | None] = mapped_column(String(16))
    lines: Mapped[list[dict] | None] = mapped_column(JSONB)
    summary: Mapped[dict | None] = mapped_column(JSONB)


class MeetingAction(Base):
    __tablename__ = "meeting_actions"
    __table_args__ = (
        UniqueConstraint("source_id", "line", name="uq_meeting_action_line"),
        CheckConstraint(
            "status IN ('pending', 'converted', 'rejected')", name="ck_meeting_action_status"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("meeting_sources.id", ondelete="CASCADE"))
    line: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    explicit_owner: Mapped[str | None] = mapped_column(String(120))
    explicit_due: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12))
    decision: Mapped[dict | None] = mapped_column(JSONB)
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
    reminder_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reminders.id", ondelete="SET NULL")
    )
