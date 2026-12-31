"""Write safe activity metadata to the existing workspace audit trail."""

from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models import AuditEvent

correlation: ContextVar[UUID | None] = ContextVar("audit_correlation", default=None)

request_outcomes: ContextVar[set[str] | None] = ContextVar("audit_request_outcomes", default=None)
LOCAL_OPERATIONS = {
    "send_email": ("email_sent", "email", "mock_mail"),
    "create_event": ("calendar_event_created", "calendar", "mock_calendar"),
    "update_event": ("calendar_event_modified", "calendar", "mock_calendar"),
    "cancel_event": ("calendar_event_cancelled", "calendar", "mock_calendar"),
    "edit_meeting": ("meeting_updated", "meetings", "meetings"),
    "delete_document": ("knowledge_document_deleted", "knowledge", "knowledge"),
    "share_document": ("knowledge_document_shared", "knowledge", "knowledge"),
    "delete_task": ("task_deleted", "tasks", "tasks"),
}

CATEGORIES = (
    "account",
    "security",
    "applications",
    "permissions",
    "assistant",
    "email",
    "calendar",
    "tasks",
    "reminders",
    "meetings",
    "knowledge",
    "automation",
    "approvals",
    "external",
    "other",
)
STATUSES = (
    "completed",
    "failed",
    "denied",
    "pending",
    "approved",
    "rejected",
    "expired",
    "attempted",
    "unknown",
    "superseded",
)
ACTORS = ("user", "assistant", "automation", "system")
ADMIN_CATEGORIES = ("account", "security", "permissions")
APPLICATIONS = (
    "application",
    "assistant",
    "mock_mail",
    "mock_calendar",
    "gmail",
    "google_calendar",
    "google_drive",
    "google_tasks",
    "outlook",
    "microsoft_calendar",
    "google",
    "microsoft",
    "tasks",
    "reminders",
    "meetings",
    "knowledge",
    "n8n",
    "workflows",
    "openai",
    "ollama",
)
ERRORS = {
    "access_denied": "Access was denied.",
    "not_available": "The requested resource was unavailable.",
    "conflict": "The request conflicts with current state.",
    "invalid_request": "The submitted values could not be used.",
    "operation_failed": "The operation did not complete.",
    "provider_failed": "The provider operation failed.",
    "provider_unconfirmed": "The provider outcome has not been confirmed.",
    "processing_failed": "Background processing failed.",
    "model_budget": "The configured model usage limit was reached.",
    "model_timeout": "The model did not respond in time.",
    "model_rate_limit": "The model service limited this request.",
    "model_invalid": "The model returned an incomplete or invalid result.",
    "model_refused": "The model declined the request.",
}

ACCOUNT_ACTIONS = (
    "account_registered",
    "account_registered_google",
    "signed_in",
    "signed_in_google",
    "signed_out",
    "password_changed",
    "password_change_failed",
    "sign_in_failed",
    "password_reset",
    "email_verify_requested",
    "email_reset_requested",
    "local_email_verified",
    "profile_updated",
    "settings_updated",
    "onboarding_completed",
)
SECURITY_ACTIONS = (
    "workspace_owner_assigned",
    "workspace_opened",
    "policy_updated",
    "authorization_denied",
)


def classification(action: str) -> tuple[str, str]:
    if action in ACCOUNT_ACTIONS:
        return "account", "failed" if action.endswith("_failed") else "completed"
    if action in SECURITY_ACTIONS:
        return "security", "denied" if action == "authorization_denied" else "completed"
    if action.startswith("capability_"):
        status = {
            "requested": "pending",
            "denied": "denied",
            "approved": "approved",
            "expired": "expired",
        }.get(action.removeprefix("capability_"), "completed")
        return "permissions", status
    if action.startswith(("approval_", "live_action_")) or action in (
        "assistant_proposed",
        "assistant_approved",
        "assistant_rejected",
        "assistant_edited",
        "meeting_edit_proposed",
        "document_action_proposed",
        "workflow_followup_proposed",
    ):
        status = {
            "proposed": "pending",
            "approved": "approved",
            "edited": "superseded",
            "blocked": "denied",
            "dispatched": "attempted",
            "rejected": "rejected",
            "expired": "expired",
            "failed": "failed",
            "unknown": "unknown",
            "sent": "completed",
        }.get(action.rsplit("_", 1)[-1], "unknown")
        return "approvals", status
    if action.startswith("meeting_"):
        if action.endswith("_rejected"):
            return "meetings", "rejected"
        return "meetings", "completed"
    if action.startswith("knowledge_"):
        return "knowledge", "attempted" if action.endswith("_reindexed") else "completed"
    if any(
        key in action
        for key in (
            "provider_",
            "_connected",
            "_disconnected",
            "_permissions_changed",
            "_mock_",
            "google_signin",
            "_authorization_failed",
        )
    ):
        return "applications", "failed" if action.endswith("_failed") else "completed"
    return "other", "unknown"


def audit(
    db: Session,
    workspace_id: UUID,
    user_id: UUID | None,
    action: str,
    *,
    actor_type: str = "user",
    category: str | None = None,
    status: str | None = None,
    application: str | None = None,
    mode: str | None = None,
    resource_id: UUID | None = None,
    permission: str | None = None,
    approval_id: UUID | None = None,
    workflow_id: UUID | None = None,
    correlation_id: UUID | None = None,
    error_code: str | None = None,
) -> None:
    inferred_category, inferred_status = classification(action)
    if (
        actor_type not in ACTORS
        or (category and category not in CATEGORIES)
        or (status and status not in STATUSES)
    ):
        raise ValueError("Use approved audit classifications.")
    if error_code is not None and error_code not in ERRORS:
        raise ValueError("Use an approved audit error code.")
    recorded = request_outcomes.get()
    if recorded is not None:
        recorded.add(status or inferred_status)
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_id=user_id,
            action=action,
            actor_type=actor_type,
            category=category or inferred_category,
            status=status or inferred_status,
            application=application,
            mode=mode,
            resource_id=resource_id,
            permission=permission,
            approval_id=approval_id,
            workflow_id=workflow_id,
            correlation_id=correlation_id or correlation.get() or uuid4(),
            error_code=error_code,
            created_at=datetime.now(UTC),
        )
    )


def category_expression():
    action = AuditEvent.action
    return func.coalesce(
        AuditEvent.category,
        case(
            (action.in_(ACCOUNT_ACTIONS), "account"),
            (action.in_(SECURITY_ACTIONS), "security"),
            (action.startswith("capability_"), "permissions"),
            (
                action.startswith("live_action_")
                | action.startswith("approval_")
                | action.in_(
                    (
                        "assistant_proposed",
                        "assistant_approved",
                        "assistant_rejected",
                        "assistant_edited",
                        "meeting_edit_proposed",
                        "document_action_proposed",
                        "workflow_followup_proposed",
                    )
                ),
                "approvals",
            ),
            (action.startswith("meeting_"), "meetings"),
            (action.startswith("knowledge_"), "knowledge"),
            (
                action.startswith("provider_")
                | action.contains("_connected")
                | action.contains("_disconnected")
                | action.contains("_mock_")
                | action.contains("_permissions_changed")
                | action.startswith("google_signin")
                | action.endswith("_authorization_failed"),
                "applications",
            ),
            else_="other",
        ),
    )


def status_expression():
    action = AuditEvent.action
    return func.coalesce(
        AuditEvent.status,
        case(
            (action == "live_action_unknown", "unknown"),
            (action == "assistant_edited", "superseded"),
            (action == "live_action_dispatched", "attempted"),
            (action == "knowledge_document_reindexed", "attempted"),
            (action.endswith("_denied") | action.endswith("_blocked"), "denied"),
            (action.endswith("_failed"), "failed"),
            (action.endswith("_expired"), "expired"),
            (action.endswith("_rejected"), "rejected"),
            (action.endswith("_approved"), "approved"),
            (action.endswith("_proposed") | (action == "capability_requested"), "pending"),
            (category_expression() == "other", "unknown"),
            else_="completed",
        ),
    )
