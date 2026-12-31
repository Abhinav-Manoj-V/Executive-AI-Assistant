"""Track model request reservations and reported token usage."""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0014"
down_revision = "20261212_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("provider", sa.String(12), nullable=False),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_llm_usage_provider_time", "llm_usage", ["provider", "created_at"])
    op.create_index("ix_llm_usage_workspace_time", "llm_usage", ["workspace_id", "created_at"])


def downgrade() -> None:
    op.drop_table("llm_usage")
