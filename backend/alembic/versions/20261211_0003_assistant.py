"""Add scoped conversations and durable approvals."""

import sqlalchemy as sa

from alembic import op

revision = "20261211_0003"
down_revision = "20261211_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_conversations_scope_update", "conversations", ["workspace_id", "owner_id", "updated_at"]
    )

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("request_id", sa.Uuid()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("conversation_id", "ordinal", name="uq_message_ordinal"),
        sa.UniqueConstraint("conversation_id", "request_id", name="uq_message_request"),
        sa.CheckConstraint(
            "kind IN ('user', 'answer', 'clarification', 'proposal')", name="ck_message_kind"
        ),
        sa.CheckConstraint("(kind = 'user') = (request_id IS NOT NULL)", name="ck_message_request"),
    )

    op.create_table(
        "action_approvals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("supersedes_id", sa.Uuid(), sa.ForeignKey("action_approvals.id"), unique=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("meeting_visibility", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("result", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("action = 'set_meeting_visibility'", name="ck_approval_action"),
        sa.CheckConstraint(
            "meeting_visibility IN ('private', 'workspace')", name="ck_approval_value"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'superseded')", name="ck_approval_status"
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)"
            " AND (status = 'approved') = (result IS NOT NULL)",
            name="ck_approval_resolution",
        ),
    )
    op.create_index(
        "ix_approvals_conversation", "action_approvals", ["conversation_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("action_approvals")
    op.drop_table("conversation_messages")
    op.drop_table("conversations")
