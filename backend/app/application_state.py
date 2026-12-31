from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.integration_models import ApplicationPreference


def legacy_grant_enabled(row, preference) -> bool:
    return preference is None or (
        preference.disconnected_at is None or row.created_at > preference.disconnected_at
    )


def application_lock(db, identity, key):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"application:{identity.workspace.id}:{identity.user.id}:{key}"},
    )


def preference_for_update(db, identity, key):
    scope = (identity.workspace.id, identity.user.id, key)
    db.execute(
        insert(ApplicationPreference)
        .values(workspace_id=scope[0], owner_id=scope[1], application=scope[2])
        .on_conflict_do_nothing()
    )
    return db.get(ApplicationPreference, scope, with_for_update=True)
