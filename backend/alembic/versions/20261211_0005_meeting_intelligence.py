"""meeting intelligence

Revision ID: 20261211_0005
Revises: 20261211_0004
Create Date: 2026-12-11 22:10:41.366512
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261211_0005"
down_revision: str | None = "20261211_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meetings",
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("held_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("series", sa.String(length=120), nullable=True),
        sa.Column("attendees", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("visibility", sa.String(length=16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("visibility IN ('private', 'workspace')", name="ck_meeting_visibility"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_meetings_workspace_date", "meetings", ["workspace_id", "held_at"], unique=False
    )
    op.create_table(
        "meeting_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("meeting_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=250), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(
            "kind <> 'audio' OR consent_at IS NOT NULL", name="ck_meeting_audio_consent"
        ),
        sa.CheckConstraint(
            "kind IN ('notes', 'transcript', 'audio')", name="ck_meeting_source_kind"
        ),
        sa.CheckConstraint(
            "state IN ('queued', 'processing', 'ready', 'failed')", name="ck_meeting_source_state"
        ),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("meeting_id", "digest", name="uq_meeting_source_digest"),
    )
    op.create_index(
        "ix_meeting_sources_meeting", "meeting_sources", ["meeting_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_meeting_sources_work", "meeting_sources", ["state", "created_at"], unique=False
    )
    op.create_table(
        "meeting_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("explicit_owner", sa.String(length=120), nullable=True),
        sa.Column("explicit_due", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("decision", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("reminder_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'converted', 'rejected')", name="ck_meeting_action_status"
        ),
        sa.ForeignKeyConstraint(["reminder_id"], ["reminders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["meeting_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "line", name="uq_meeting_action_line"),
    )


def downgrade() -> None:
    op.drop_table("meeting_actions")
    op.drop_index("ix_meeting_sources_work", table_name="meeting_sources")
    op.drop_index("ix_meeting_sources_meeting", table_name="meeting_sources")
    op.drop_table("meeting_sources")
    op.drop_index("ix_meetings_workspace_date", table_name="meetings")
    op.drop_table("meetings")
