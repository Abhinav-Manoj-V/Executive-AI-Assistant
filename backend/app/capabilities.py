from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.capability_models import CapabilityGrant, CapabilityRequest
from app.identity_api import audit
from app.models import WorkspaceMembership

CAPABILITIES = {
    "mail_read": ("Read mock email", "Mock inbox", "Find messages, context and replies."),
    "mail_send": ("Send mock email", "Mock inbox", "Prepare a separately reviewed simulated send."),
    "calendar_read": ("Read mock calendars", "Mock Calendar", "Check schedules and availability."),
    "calendar_write": (
        "Change mock calendar",
        "Mock Calendar",
        "Propose events, changes and cancellations.",
    ),
    "tasks": (
        "Manage tasks and reminders",
        "Tasks & reminders",
        "Prepare or update local follow-ups.",
    ),
    "meetings": (
        "Process meeting intelligence",
        "Meetings",
        "Read permitted meeting records and process sources.",
    ),
    "meeting_write": (
        "Modify meeting records",
        "Meetings",
        "Propose edits to an existing meeting.",
    ),
    "knowledge": (
        "Read and index Knowledge",
        "Knowledge",
        "Index documents, retrieve text and open citations.",
    ),
    "sharing": (
        "Share private workspace information",
        "Meetings & Knowledge",
        "Review who can access a private record.",
    ),
    "deletion": (
        "Delete important records",
        "Workspace records",
        "Review removal of a task or indexed document.",
    ),
    "automation": (
        "Run workflows and schedules",
        "n8n workflows",
        "Prepare briefings, meeting follow-ups and reminder delivery.",
    ),
}
for key, application in (
    ("gmail", "Gmail"),
    ("outlook", "Microsoft Outlook"),
    ("google_calendar", "Google Calendar"),
    ("microsoft_calendar", "Microsoft Calendar"),
):
    CAPABILITIES[key + "_read"] = (
        "Read " + application,
        application,
        "Read data using the current OAuth grant.",
    )
    CAPABILITIES[key + "_write"] = (
        "Change " + application,
        application,
        "Execute the individually approved live operation.",
    )

CAPABILITIES["google_drive_read"] = (
    "Read Google Drive",
    "Google Drive",
    "Find and retrieve authorized documents.",
)

LIFETIME = timedelta(hours=24)
WORKFLOW_CAPABILITIES = {
    "daily": ("automation", "calendar_read", "mail_read", "tasks", "meetings"),
    "prep": ("automation", "calendar_read", "mail_read", "meetings", "knowledge"),
    "post": ("automation", "meetings", "knowledge", "mail_send", "tasks"),
    "reminders": ("automation", "tasks", "calendar_read"),
}


def guard(db, workspace):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"capability:{workspace}"},
    )


@contextmanager
def dispatch_guard(db, workspace):
    # Use a separate connection so the claim can commit before the provider call.
    with db.get_bind().connect() as connection:
        params = {"key": f"capability:{workspace}"}
        connection.execute(text("SELECT pg_advisory_lock(hashtextextended(:key, 0))"), params)
        connection.commit()
        try:
            yield
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key, 0))"), params)


def is_owner(identity):
    return identity.workspace.owner_id == identity.user.id


def business_approver(identity):
    if identity.workspace.owner_id is not None and not is_owner(identity):
        raise HTTPException(
            403, "Only the workspace owner can approve private business operations."
        )


def versions(db, workspace, user, keys):
    if not keys:
        return {}
    if not db.get(WorkspaceMembership, (workspace, user)):
        return {}
    grants = db.execute(
        select(CapabilityGrant.capability, CapabilityGrant.status, CapabilityGrant.version).where(
            CapabilityGrant.workspace_id == workspace, CapabilityGrant.capability.in_(keys)
        )
    )
    present = {key: (state, version) for key, state, version in grants}
    return {key: present[key][1] for key in keys if key in present and present[key][0] == "granted"}


def permitted(db, workspace, user, keys):
    return len(versions(db, workspace, user, keys)) == len(set(keys))


def request_missing(db, workspace, user, keys, reason):
    now = datetime.now(UTC)
    for key in sorted(set(keys)):
        old = db.scalar(
            select(CapabilityRequest).where(
                CapabilityRequest.workspace_id == workspace,
                CapabilityRequest.capability == key,
                CapabilityRequest.status == "pending",
                CapabilityRequest.created_at <= now - LIFETIME,
            )
        )
        if old:
            old.status, old.decided_at = "expired", now
            db.flush()
        saved = db.scalar(
            insert(CapabilityRequest)
            .values(
                workspace_id=workspace,
                requested_by=user,
                capability=key,
                reason=reason,
            )
            .on_conflict_do_nothing()
            .returning(CapabilityRequest.id)
        )
        if saved:
            audit(db, workspace, user, "capability_requested", permission=key, resource_id=saved)


def require(db, identity, keys, reason, *, request=True, lock=True, commit_request=True):
    workspace, user = identity.workspace.id, identity.user.id
    if lock:
        guard(db, workspace)
    available = versions(db, workspace, user, keys)
    missing = set(keys) - available.keys()
    if missing:
        if request:
            request_missing(db, workspace, user, missing, reason)
            if commit_request:
                db.commit()
        labels = ", ".join(CAPABILITIES[key][0] for key in sorted(missing))
        raise HTTPException(
            403, f"Permission required: {labels}. Review Permissions or Approval Centre."
        )
    return available


def verify_version(current, expected):
    if expected is None:
        return all(version == 0 for version in current.values())
    return expected == current


def action_keys(action):
    mapping = {
        "send_email": ("mail_send",),
        "create_event": ("calendar_read", "calendar_write"),
        "update_event": ("calendar_read", "calendar_write"),
        "cancel_event": ("calendar_read", "calendar_write"),
        "delete_task": ("deletion",),
        "delete_document": ("deletion",),
        "edit_meeting": ("meetings", "meeting_write"),
        "share_document": ("knowledge", "sharing"),
        "set_meeting_visibility": (),
    }
    keys = mapping[action.action]
    if action.action == "edit_meeting" and action.visibility == "workspace":
        keys += ("sharing",)
    if action.action == "send_email" and action.reply_to_id:
        keys += ("mail_read",)
    return keys


def live_keys(application, action):
    keys = (application + "_write",)
    if (
        action.action in {"update_event", "cancel_event"}
        or action.action == "create_event"
        or getattr(action, "thread_id", None)
    ):
        keys += (application + "_read",)
    return keys
