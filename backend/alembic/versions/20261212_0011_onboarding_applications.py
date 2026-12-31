"""Persist onboarding and workspace application grants."""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0011"
down_revision = "20261212_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("onboarding_step", sa.SmallInteger(), server_default="0", nullable=False)
    )
    op.add_column("users", sa.Column("onboarding_completed_at", sa.DateTime(timezone=True)))
    op.add_column("oauth_attempts", sa.Column("application", sa.String(24)))
    op.add_column(
        "oauth_attempts",
        sa.Column("return_to_setup", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "provider_connections",
        sa.Column("application", sa.String(24), server_default="bundle", nullable=False),
    )
    op.drop_constraint("uq_provider_connection", "provider_connections", type_="unique")
    op.create_unique_constraint(
        "uq_provider_application",
        "provider_connections",
        ["workspace_id", "owner_id", "provider", "application"],
    )
    op.create_table(
        "application_preferences",
        sa.Column("workspace_id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), primary_key=True),
        sa.Column("application", sa.String(24), primary_key=True),
        sa.Column("mock", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("synced_connection_id", sa.Uuid()),
        sa.Column("last_error", sa.String(160)),
        sa.Column("disconnected_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["workspace_id", "owner_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("application_preferences")
    op.execute("DELETE FROM provider_connections WHERE application <> 'bundle'")
    op.drop_constraint("uq_provider_application", "provider_connections", type_="unique")
    op.create_unique_constraint(
        "uq_provider_connection", "provider_connections", ["workspace_id", "owner_id", "provider"]
    )
    op.drop_column("provider_connections", "application")
    op.drop_column("oauth_attempts", "return_to_setup")
    op.drop_column("oauth_attempts", "application")
    op.drop_column("users", "onboarding_completed_at")
    op.drop_column("users", "onboarding_step")
