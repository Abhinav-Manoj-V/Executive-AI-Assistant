from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.application_catalog import RESOURCE_APPLICATIONS, normalize_scopes
from app.application_state import preference_for_update
from app.audit import audit
from app.capabilities import WORKFLOW_CAPABILITIES
from app.integration_api import scoped_connection
from app.integration_oauth import access_token
from app.integration_providers import CALENDAR, GMAIL, ProviderError

LIVE_RESOURCES = {
    "daily": ("inbox", "calendar"),
    "prep": ("inbox", "calendar"),
    "post": ("inbox",),
    "reminders": ("calendar",),
}


def workflow_keys(kind, provider="mock"):
    if provider == "mock":
        return WORKFLOW_CAPABILITIES[kind]
    retained = tuple(
        key
        for key in WORKFLOW_CAPABILITIES[kind]
        if key not in {"mail_read", "mail_send", "calendar_read"}
    )
    return retained + tuple(
        RESOURCE_APPLICATIONS[provider, resource] + ("_write" if kind == "post" else "_read")
        for resource in LIVE_RESOURCES[kind]
    )


def provider_scope(provider, resource, *, write=False):
    if resource == "calendar":
        return CALENDAR if provider == "google" else "Calendars.ReadWrite"
    if provider == "google":
        return GMAIL[int(write)]
    return "Mail.Send" if write else "Mail.Read"


def workflow_connections(db, workspace, user, kind, provider, *, lock=False):
    snapshots = {}
    for resource in LIVE_RESOURCES[kind]:
        application = RESOURCE_APPLICATIONS[provider, resource]
        grant = scoped_connection(db, workspace, user, provider, application, lock=lock)
        scope = provider_scope(provider, resource, write=kind == "post")
        if grant is None or scope.casefold() not in normalize_scopes(grant.scopes):
            raise HTTPException(
                409, "Connect the required application and approve its provider access."
            )
        snapshots[resource] = str(grant.id)
    return snapshots


def verify_connections(db, row, *, lock=False):
    provider = row.data.get("provider", "mock")
    if provider == "mock":
        return
    current = workflow_connections(
        db, row.workspace_id, row.owner_id, row.kind, provider, lock=lock
    )
    if current != row.data.get("connections"):
        raise HTTPException(409, "The workflow’s connected account changed. Start a new run.")


def read_live(
    db,
    adapters,
    workspace,
    user,
    provider,
    resource,
    fetch,
    *,
    workflow_id=None,
    actor="automation",
):
    application = RESOURCE_APPLICATIONS[provider, resource]
    grant = scoped_connection(db, workspace, user, provider, application, lock=True)
    if grant is None or not adapters.configured(provider):
        raise HTTPException(409, "Connect the required application in this workspace.")
    identity = SimpleNamespace(
        workspace=SimpleNamespace(id=workspace), user=SimpleNamespace(id=user)
    )
    required = provider_scope(provider, resource)
    token = access_token(adapters, grant, required, db, identity, commit_failures=False)
    try:
        value = fetch(adapters, token)
    except ProviderError as exc:
        if exc.provider_status != 401:
            raise
        token = access_token(
            adapters, grant, required, db, identity, force_refresh=True, commit_failures=False
        )
        value = fetch(adapters, token)
    preference = preference_for_update(db, identity, application)
    preference.last_synced_at = datetime.now(UTC)
    preference.synced_connection_id = grant.id
    preference.last_error = None
    audit(
        db,
        workspace,
        user,
        "email_retrieved" if resource == "inbox" else "calendar_retrieved",
        category="email" if resource == "inbox" else "calendar",
        status="completed",
        application=application,
        permission=application + "_read",
        actor_type=actor,
        workflow_id=workflow_id,
        correlation_id=workflow_id,
        mode="mock" if adapters.transport is not None else "live",
    )
    return value


def time_value(value, timezone):
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.min, tzinfo=ZoneInfo(timezone))
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("The provider did not include a timezone.")
    return stamp


def live_calendar(adapters, provider, token, start, end, timezone):
    output = []
    for row in adapters.calendar_window(provider, token, start, end):
        zone = row.get("timezone") or timezone
        begins, finishes = time_value(row["starts_at"], zone), time_value(row["ends_at"], zone)
        if begins < end and finishes > start:
            output.append(SimpleNamespace(**{**row, "starts_at": begins, "ends_at": finishes}))
    return sorted(output, key=lambda row: row.starts_at)


def schedule_window(now):
    return now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)


def live_window(now):
    return now, now + timedelta(minutes=90)
