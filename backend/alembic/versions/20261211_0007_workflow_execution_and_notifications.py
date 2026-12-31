"""workflow execution and notifications

Revision ID: 20261211_0007
Revises: 20261211_0006
Create Date: 2026-12-11 22:50:59.452341
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261211_0007"
down_revision: str | None = "20261211_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workflow_ticks",
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("bucket", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error", sa.String(length=200), nullable=True),
        sa.CheckConstraint(
            "kind IN ('daily', 'prep', 'post', 'reminders')", name="ck_workflow_tick_kind"
        ),
        sa.PrimaryKeyConstraint("kind", "bucket"),
    )
    op.create_table(
        "workflow_notifications",
        sa.Column("dedupe_key", sa.String(length=130), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=190), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "owner_id", "dedupe_key", name="uq_workflow_notification_key"
        ),
    )
    op.create_index(
        "ix_workflow_notification_scope",
        "workflow_notifications",
        ["workspace_id", "owner_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "workflow_runs",
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("trigger", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("run_key", sa.String(length=100), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=200), nullable=True),
        sa.Column("next_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('daily', 'prep', 'post', 'reminders')", name="ck_workflow_run_kind"
        ),
        sa.CheckConstraint(
            "status IN ('queued','waiting_source','waiting_review','waiting_index',"
            "'completed','failed')",
            name="ck_workflow_run_status",
        ),
        sa.CheckConstraint("trigger IN ('manual','n8n')", name="ck_workflow_trigger"),
        sa.ForeignKeyConstraint(["approval_id"], ["action_approvals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "owner_id", "kind", "run_key", name="uq_workflow_run_key"
        ),
    )
    op.create_index("ix_workflow_due", "workflow_runs", ["status", "next_at"], unique=False)
    op.create_index(
        "ix_workflow_scope",
        "workflow_runs",
        ["workspace_id", "owner_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "workflow_steps",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('waiting','completed','failed')", name="ck_workflow_step_status"
        ),
        sa.ForeignKeyConstraint(["run_id"], ["workflow_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("run_id", "name"),
    )

    op.execute("""
        CREATE FUNCTION public.enqueue_workflow_tick(tick_kind text)
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $$
        BEGIN
            IF tick_kind IS NULL OR tick_kind NOT IN ('daily', 'prep', 'post', 'reminders') THEN
                RAISE EXCEPTION 'Unsupported workflow trigger' USING ERRCODE = '22023';
            END IF;
            INSERT INTO public.workflow_ticks (kind, bucket)
            VALUES (tick_kind, pg_catalog.date_trunc('minute', pg_catalog.clock_timestamp()))
            ON CONFLICT (kind, bucket) DO NOTHING;
            RETURN FOUND;
        END;
        $$;
        REVOKE ALL ON FUNCTION public.enqueue_workflow_tick(text) FROM PUBLIC;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION public.enqueue_workflow_tick(text)")
    op.drop_table("workflow_steps")
    op.drop_index("ix_workflow_scope", table_name="workflow_runs")
    op.drop_index("ix_workflow_due", table_name="workflow_runs")
    op.drop_table("workflow_runs")
    op.drop_index("ix_workflow_notification_scope", table_name="workflow_notifications")
    op.drop_table("workflow_notifications")
    op.drop_table("workflow_ticks")
