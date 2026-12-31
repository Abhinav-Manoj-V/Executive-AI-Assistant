"""Extend the workspace audit trail with structured, append-only activity."""

import sqlalchemy as sa

from alembic import op

revision = "20261212_0013"
down_revision = "20261212_0012"
branch_labels = None
depends_on = None

TEXT_COLUMNS = {
    "actor_type": 16,
    "category": 24,
    "status": 16,
    "application": 32,
    "mode": 12,
    "permission": 64,
    "error_code": 32,
}
ID_COLUMNS = ("resource_id", "approval_id", "workflow_id", "correlation_id")


def upgrade() -> None:
    op.alter_column("audit_events", "action", type_=sa.String(64))
    for name, length in TEXT_COLUMNS.items():
        op.add_column("audit_events", sa.Column(name, sa.String(length)))
    for name in ID_COLUMNS:
        op.add_column("audit_events", sa.Column(name, sa.Uuid()))
    op.execute("""
        CREATE FUNCTION public.reject_audit_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF pg_trigger_depth() = 1 THEN
                RAISE EXCEPTION 'Audit events are append-only' USING ERRCODE = '42501';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER audit_events_no_mutation
            BEFORE UPDATE OR DELETE ON public.audit_events
            FOR EACH ROW EXECUTE FUNCTION public.reject_audit_mutation();
        CREATE TRIGGER audit_events_no_truncate
            BEFORE TRUNCATE ON public.audit_events
            FOR EACH STATEMENT EXECUTE FUNCTION public.reject_audit_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_events_no_truncate ON public.audit_events")
    op.execute("DROP TRIGGER audit_events_no_mutation ON public.audit_events")
    op.execute("DROP FUNCTION public.reject_audit_mutation()")
    for name in (*ID_COLUMNS, *TEXT_COLUMNS):
        op.drop_column("audit_events", name)
    op.alter_column(
        "audit_events",
        "action",
        type_=sa.String(40),
        postgresql_using="left(action, 40)",
    )
