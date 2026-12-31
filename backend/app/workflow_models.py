from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.knowledge_models import Base
from app.productivity_models import Owned


class WorkflowTick(Base):
    __tablename__ = "workflow_ticks"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('daily', 'prep', 'post', 'reminders')", name="ck_workflow_tick_kind"
        ),
    )

    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    bucket: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(server_default="0")
    error: Mapped[str | None] = mapped_column(String(200))


class WorkflowRun(Owned, Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_id", "kind", "run_key", name="uq_workflow_run_key"),
        CheckConstraint(
            "kind IN ('daily', 'prep', 'post', 'reminders')", name="ck_workflow_run_kind"
        ),
        CheckConstraint(
            "status IN ('queued','waiting_source','waiting_review','waiting_index',"
            "'completed','failed')",
            name="ck_workflow_run_status",
        ),
        CheckConstraint("trigger IN ('manual','n8n')", name="ck_workflow_trigger"),
        Index("ix_workflow_due", "status", "next_at"),
        Index("ix_workflow_scope", "workspace_id", "owner_id", "created_at"),
    )

    kind: Mapped[str] = mapped_column(String(12))
    trigger: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(20))
    run_key: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[UUID | None] = mapped_column(Uuid)
    data: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
    attempts: Mapped[int]
    error: Mapped[str | None] = mapped_column(String(200))
    next_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approval_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("action_approvals.id", ondelete="SET NULL")
    )


class WorkflowStep(Base):
    __tablename__ = "workflow_steps"
    __table_args__ = (
        CheckConstraint(
            "status IN ('waiting','completed','failed')", name="ck_workflow_step_status"
        ),
    )

    run_id: Mapped[UUID] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(30), primary_key=True)
    status: Mapped[str] = mapped_column(String(12))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WorkflowNotification(Owned, Base):
    __tablename__ = "workflow_notifications"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "owner_id", "dedupe_key", name="uq_workflow_notification_key"
        ),
        Index("ix_workflow_notification_scope", "workspace_id", "owner_id", "created_at"),
    )

    dedupe_key: Mapped[str] = mapped_column(String(130))
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(190))
    target_id: Mapped[UUID | None] = mapped_column(Uuid)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
