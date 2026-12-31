from fastapi import APIRouter

from app.assistant_schemas import approval_card
from app.capability_api import permissions
from app.identity_api import CurrentIdentity, Db
from app.integration_api import render
from app.integration_api import scoped as live_scope
from app.integration_models import LiveApproval
from app.models import ActionApproval
from app.productivity_service import scoped

router = APIRouter(prefix="/api/v1/approval-centre")

OPERATIONS = {
    "send_email": ("Send email", "Delivers the exact reviewed message to the listed recipient."),
    "create_event": ("Create calendar event", "Adds the reviewed event and may notify attendees."),
    "update_event": (
        "Modify calendar event",
        "Changes the reviewed event and may notify attendees.",
    ),
    "cancel_event": (
        "Cancel calendar event",
        "Cancels the reviewed event and may notify attendees.",
    ),
    "edit_meeting": ("Modify meeting record", "Updates the exact meeting revision and visibility."),
    "delete_task": ("Delete task", "Removes the task and its linked reminders."),
    "delete_document": ("Delete document", "Removes the document and citations from Knowledge."),
    "share_document": (
        "Share document",
        "Gives workspace members access to the reviewed document.",
    ),
    "set_meeting_visibility": (
        "Set default meeting privacy",
        "Changes the administrative default for future meetings.",
    ),
}


PURPOSES = {
    "send_email": "Send the reviewed message to its intended recipient.",
    "create_event": "Reserve the requested time on the calendar.",
    "update_event": "Bring an existing event in line with the reviewed plan.",
    "cancel_event": "Free the time and cancel the existing event.",
    "edit_meeting": "Apply the requested corrections to the meeting record.",
    "share_document": "Make the selected document accessible to workspace members.",
    "delete_task": "Clear the selected task and its scheduled reminders.",
    "delete_document": "Withdraw the indexed copy of the selected document.",
    "set_meeting_visibility": "Set the workspace policy for new meeting records.",
}


def local_item(row):
    card = approval_card(row)
    application = {
        "send_email": "Mock inbox",
        "create_event": "Mock Calendar",
        "update_event": "Mock Calendar",
        "cancel_event": "Mock Calendar",
        "delete_task": "Tasks & reminders",
        "delete_document": "Knowledge",
        "share_document": "Knowledge",
    }.get(row.action, "Meetings")
    name, consequences = OPERATIONS[row.action]
    if row.action == "edit_meeting" and row.payload.get("visibility") == "workspace":
        consequences = "Makes the meeting and its processed sources visible to workspace members."
    if row.action == "send_email":
        consequences = "Records the reviewed message in the mock Sent folder."
    if application == "Mock Calendar":
        consequences = "Updates the mock calendar using the reviewed details."
    return {
        "id": row.id,
        "ledger": "local",
        "operation": name,
        "application": application,
        "reason": PURPOSES[row.action],
        "consequences": consequences,
        "parameters": card.proposal.model_dump(mode="json"),
        "status": "executed" if card.status == "approved" else card.status,
        "receipt": card.result,
        "created_at": row.created_at,
    }


def live_item(row):
    card = render(row)
    action = row.payload["action"]
    name, consequences = OPERATIONS[action]
    application = (
        ("Gmail" if row.provider == "google" else "Microsoft Outlook")
        if action == "send_email"
        else ("Google Calendar" if row.provider == "google" else "Microsoft Calendar")
    )
    return {
        "id": row.id,
        "ledger": "live",
        "operation": name,
        "application": application,
        "account": row.account,
        "reason": PURPOSES[action],
        "consequences": consequences,
        "parameters": row.payload,
        "fingerprint": row.fingerprint,
        "status": {"sent": "executed", "dispatching": "approved"}.get(
            card["status"], card["status"]
        ),
        "receipt": card["receipt"],
        "created_at": row.created_at,
    }


@router.get("")
def centre(db: Db, identity: CurrentIdentity):
    items = [
        local_item(row)
        for row in db.scalars(
            scoped(ActionApproval, identity)
            .order_by(ActionApproval.created_at.desc(), ActionApproval.id.desc())
            .limit(100)
        )
    ] + [
        live_item(row)
        for row in db.scalars(
            live_scope(identity)
            .order_by(LiveApproval.created_at.desc(), LiveApproval.id.desc())
            .limit(100)
        )
    ]
    return {
        **permissions(db, identity),
        "actions": sorted(items, key=lambda item: (item["created_at"], item["id"]), reverse=True),
    }
