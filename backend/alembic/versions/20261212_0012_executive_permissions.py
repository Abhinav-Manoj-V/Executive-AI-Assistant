"""Add policy grants and scoped requests to existing approval mechanisms."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "20261212_0012"
down_revision = "20261212_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("action_approvals", "live_approvals"):
        op.add_column(table, sa.Column("permission_versions", JSONB()))
    op.add_column("action_approvals", sa.Column("resolution", sa.String(16)))
    op.add_column("action_approvals", sa.Column("resolution_detail", sa.String(512)))
    op.add_column("live_approvals", sa.Column("supersedes_id", sa.Uuid()))
    op.create_unique_constraint("uq_live_approval_supersedes", "live_approvals", ["supersedes_id"])
    op.create_table(
        "capability_grants",
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("capability", sa.String(32), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "capability_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("capability", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(240), nullable=False),
        sa.Column("status", sa.String(12), server_default="pending", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "uq_pending_capability",
        "capability_requests",
        ["workspace_id", "capability"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_table("capability_requests")
    op.drop_table("capability_grants")
    op.drop_constraint("uq_live_approval_supersedes", "live_approvals", type_="unique")
    op.drop_column("live_approvals", "supersedes_id")
    op.drop_column("action_approvals", "resolution_detail")
    op.drop_column("action_approvals", "resolution")
    for table in ("action_approvals", "live_approvals"):
        op.drop_column(table, "permission_versions")
