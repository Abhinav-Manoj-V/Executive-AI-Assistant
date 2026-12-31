"""Add personal workspace ownership, setup state and session revocation.

Revision ID: 20261212_0009
Revises: 20261212_0008
"""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0009"
down_revision = "20261212_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("setup_pending", sa.Boolean(), server_default="false", nullable=False)
    )
    for table in ("users", "login_sessions"):
        op.add_column(
            table, sa.Column("credential_version", sa.Integer(), server_default="0", nullable=False)
        )
    op.add_column("workspaces", sa.Column("owner_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_workspaces_owner", "workspaces", "users", ["owner_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("fk_workspaces_owner", "workspaces", type_="foreignkey")
    op.drop_column("workspaces", "owner_id")
    op.drop_column("login_sessions", "credential_version")
    op.drop_column("users", "credential_version")
    op.drop_column("users", "setup_pending")
