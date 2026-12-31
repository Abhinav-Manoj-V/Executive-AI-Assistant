from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class Owned:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MockMail(Owned, Base):
    __tablename__ = "mock_mail"
    __table_args__ = (
        Index("ix_mock_mail_scope_time", "workspace_id", "owner_id", "created_at"),
        Index("ix_mock_mail_thread", "workspace_id", "owner_id", "thread_id"),
        CheckConstraint("direction IN ('inbox', 'sent')", name="ck_mock_mail_direction"),
    )

    thread_id: Mapped[UUID] = mapped_column(Uuid)
    direction: Mapped[str] = mapped_column(String(8))
    sender: Mapped[str] = mapped_column(String(254))
    recipient: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    important: Mapped[bool]


class CalendarEvent(Owned, Base):
    __tablename__ = "calendar_events"
    __table_args__ = (
        Index("ix_calendar_scope_start", "workspace_id", "owner_id", "starts_at"),
        CheckConstraint("ends_at > starts_at", name="ck_event_interval"),
        CheckConstraint("revision > 0", name="ck_event_revision"),
    )

    title: Mapped[str] = mapped_column(String(160))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attendees: Mapped[list[str]] = mapped_column(JSONB)
    all_day: Mapped[bool]
    cancelled: Mapped[bool]
    revision: Mapped[int] = mapped_column(Integer)


class Task(Owned, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_scope_due", "workspace_id", "owner_id", "due_at"),
        CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_task_priority"),
        CheckConstraint("status IN ('pending', 'completed')", name="ck_task_status"),
        CheckConstraint("revision > 0", name="ck_task_revision"),
    )

    title: Mapped[str] = mapped_column(String(160))
    priority: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(12))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_id: Mapped[UUID | None] = mapped_column(ForeignKey("mock_mail.id", ondelete="SET NULL"))
    revision: Mapped[int] = mapped_column(Integer)


class Reminder(Owned, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_scope_due", "workspace_id", "owner_id", "due_at"),
        Index("ix_reminders_task", "task_id"),
    )

    title: Mapped[str] = mapped_column(String(160))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    dismissed: Mapped[bool]


class ProductivitySeed(Base):
    __tablename__ = "productivity_seeds"

    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
