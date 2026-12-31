import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, TypeAdapter
from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import insert

from app.application_catalog import RESOURCE_APPLICATIONS, normalize_scopes
from app.application_state import legacy_grant_enabled, preference_for_update
from app.capabilities import (
    LIFETIME,
    business_approver,
    dispatch_guard,
    guard,
    live_keys,
    require,
    verify_version,
)
from app.google_workspace import (
    drive_download,
    drive_list,
    gmail_thread,
    reply_target,
)
from app.identity_api import COOKIE_NAME, CurrentIdentity, Db, audit, same_origin, security_log
from app.integration_models import (
    ApplicationPreference,
    GoogleIdentity,
    LiveApproval,
    ProviderConnection,
)
from app.integration_oauth import (
    FLOW_COOKIE,
    Callback,
    access_token,
    connection_query,
    save_callback,
    start,
)
from app.integration_providers import CALENDAR, DRIVE_READ, GMAIL, ProviderError
from app.integration_schemas import (
    Decision,
    EmailWrite,
    LiveAction,
    Proposal,
    Provider,
    RemoteKey,
    Resource,
    StartAuth,
)

router = APIRouter(prefix="/api/v1/integrations")
origin = [Depends(same_origin)]
actions = TypeAdapter(LiveAction)


def render(row):
    expired = row.status == "dispatching" and row.dispatch_at <= datetime.now(UTC) - timedelta(
        minutes=2
    )
    return {
        "id": row.id,
        "provider": row.provider,
        "account": row.account,
        "payload": row.payload,
        "fingerprint": row.fingerprint,
        "status": "unknown"
        if expired
        else (
            "expired"
            if row.status == "pending" and row.created_at + LIFETIME <= datetime.now(UTC)
            else row.status
        ),
        "supersedes_id": row.supersedes_id,
        "receipt": "Check the provider before creating a new request." if expired else row.receipt,
        "created_at": row.created_at,
    }


def scoped(identity):
    return select(LiveApproval).where(
        LiveApproval.workspace_id == identity.workspace.id,
        LiveApproval.owner_id == identity.user.id,
    )


def resource_connection(db, identity, provider, application, *, lock=False):
    return scoped_connection(
        db, identity.workspace.id, identity.user.id, provider, application, lock=lock
    )


def scoped_connection(db, workspace, user, provider, application, *, lock=False):
    query = (
        select(ProviderConnection)
        .where(
            ProviderConnection.workspace_id == workspace,
            ProviderConnection.owner_id == user,
            ProviderConnection.provider == provider,
            ProviderConnection.application.in_((application, "bundle")),
        )
        .order_by(case((ProviderConnection.application == application, 0), else_=1))
        .limit(1)
    )
    row = db.scalar(query.with_for_update() if lock else query)
    if row and row.application == "bundle":
        scope = (workspace, user, application)
        if not legacy_grant_enabled(row, db.get(ApplicationPreference, scope)):
            return None
    return row


def connected(db, identity, provider, application):
    row = resource_connection(db, identity, provider, application, lock=True)
    if not row:
        raise HTTPException(409, "Connect this provider in the active workspace.")
    return row


@router.get("/capabilities")
def capabilities(request: Request):
    return {
        "google_signin": request.app.state.providers.configured("google"),
        "assistant_mode": request.app.state.settings.assistant_provider,
    }


@router.get("")
def connections(request: Request, db: Db, identity: CurrentIdentity):
    result = []
    for provider in ("google", "microsoft"):
        row = db.scalar(connection_query(identity, provider))
        mail = resource_connection(db, identity, provider, RESOURCE_APPLICATIONS[provider, "inbox"])
        calendar = resource_connection(
            db, identity, provider, RESOURCE_APPLICATIONS[provider, "calendar"]
        )
        drive = (
            db.scalar(connection_query(identity, provider, "google_drive"))
            if provider == "google"
            else None
        )
        result.append(
            {
                "provider": provider,
                "configured": request.app.state.providers.configured(provider),
                "account": row.label if row else None,
                "scopes": row.scopes if row else [],
                "mail_account": mail.label if mail else None,
                "calendar_account": calendar.label if calendar else None,
                "drive_account": drive.label
                if drive and DRIVE_READ in normalize_scopes(drive.scopes)
                else None,
            }
        )
    linked = db.scalar(
        select(GoogleIdentity.subject).where(GoogleIdentity.user_id == identity.user.id)
    )
    return {"connections": result, "google_linked": linked is not None}


@router.post("/{provider}/start", dependencies=origin)
def begin(provider: Provider, data: StartAuth, request: Request, response: Response, db: Db):
    return start(db, request, response, provider, data.purpose)


@router.post("/{provider}/callback")
def complete(provider: Provider, data: Callback, request: Request, response: Response, db: Db):
    try:
        destination = save_callback(db, request, response, provider, data)
    except HTTPException as exc:
        db.rollback()
        security_log.warning(
            "oauth_callback_denied provider=%s status=%s", provider, exc.status_code
        )
        destination = (
            "/integrations?oauth=failed"
            if request.cookies.get(COOKIE_NAME)
            else "/login?oauth=failed"
        )
    response.delete_cookie(FLOW_COOKIE, httponly=True, samesite="lax")
    return {"destination": destination}


@router.post("/google/unlink", dependencies=origin)
def unlink(db: Db, identity: CurrentIdentity):
    if not identity.user.password_hash:
        raise HTTPException(409, "Set a local password before removing Google sign-in.")
    db.execute(delete(GoogleIdentity).where(GoogleIdentity.user_id == identity.user.id))
    audit(db, identity.workspace.id, identity.user.id, "google_signin_unlinked")
    db.commit()
    return {"unlinked": True}


@router.post("/{provider}/disconnect", dependencies=origin)
def disconnect(provider: Provider, db: Db, identity: CurrentIdentity):
    guard(db, identity.workspace.id)
    row = db.scalar(connection_query(identity, provider).with_for_update())
    if row:
        db.delete(row)
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "provider_disconnected",
            application=provider,
        )
        db.commit()
    return {"disconnected": True}


def live_read(request, db, identity, provider, application, required, action, category, fetch):
    permission = application + "_read"
    require(db, identity, (permission,), "Read records from the connected application.")
    row = connected(db, identity, provider, application)
    adapters = request.app.state.providers
    mode = "mock" if adapters.transport is not None else "live"
    try:
        token = access_token(adapters, row, required, db, identity)
        try:
            result = fetch(adapters, token)
        except ProviderError as exc:
            if exc.provider_status != 401:
                raise
            token = access_token(adapters, row, required, db, identity, force_refresh=True)
            result = fetch(adapters, token)
    except HTTPException as exc:
        preference = preference_for_update(db, identity, application)
        preference.last_error = str(exc.detail)[:160]
        denied = exc.status_code == 403 or getattr(exc, "provider_status", None) == 403
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            action,
            category=category,
            status="denied" if denied else "failed",
            application=application,
            permission=permission,
            mode=mode,
            error_code="access_denied" if denied else "provider_failed",
        )
        db.commit()
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        preference = preference_for_update(db, identity, application)
        preference.last_error = "The provider returned an invalid result."
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            action,
            category=category,
            status="failed",
            application=application,
            permission=permission,
            mode=mode,
            error_code="provider_failed",
        )
        db.commit()
        raise HTTPException(502, "The provider returned an invalid result.") from exc
    preference = preference_for_update(db, identity, application)
    preference.last_synced_at = datetime.now(UTC)
    preference.synced_connection_id = row.id
    preference.last_error = None
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        action,
        category=category,
        status="completed",
        application=application,
        permission=permission,
        mode=mode,
    )
    db.commit()
    return result


@router.get("/google/gmail/threads/{key}")
def read_thread(key: RemoteKey, request: Request, db: Db, identity: CurrentIdentity):
    return live_read(
        request,
        db,
        identity,
        "google",
        "gmail",
        GMAIL[0],
        "email_thread_retrieved",
        "email",
        lambda adapters, token: gmail_thread(adapters.call, token, key),
    )


@router.get("/microsoft/outlook/thread")
def read_outlook_thread(key: RemoteKey, request: Request, db: Db, identity: CurrentIdentity):
    return live_read(
        request,
        db,
        identity,
        "microsoft",
        "outlook",
        "Mail.Read",
        "email_thread_retrieved",
        "email",
        lambda adapters, token: adapters.outlook_thread(token, key),
    )


@router.post("/microsoft/outlook/thread/draft", dependencies=origin)
def draft_outlook_reply(
    key: RemoteKey, message: RemoteKey, request: Request, db: Db, identity: CurrentIdentity
):
    business_approver(identity)

    def prepare(adapters, token):
        recipient, subject = adapters.outlook_reply_target(token, key, message)
        return reply_draft(key, message, recipient, subject)

    return live_read(
        request,
        db,
        identity,
        "microsoft",
        "outlook",
        "Mail.Read",
        "email_draft_generated",
        "email",
        prepare,
    )


def reply_draft(key, message, recipient, subject):
    topic = subject[3:].lstrip() if subject.lower().startswith("re:") else subject
    return {
        "recipient": recipient,
        "subject": subject,
        "thread_id": key,
        "reply_message_id": message,
        "body": f"Hello,\n\nThank you for your message about {topic}.\n\n"
        "I will review the details and follow up.\n\nBest regards,",
    }


@router.post("/google/gmail/threads/{key}/draft/{message}", dependencies=origin)
def draft_reply(
    key: RemoteKey, message: RemoteKey, request: Request, db: Db, identity: CurrentIdentity
):
    business_approver(identity)

    def prepare(adapters, token):
        recipient, subject, _, _ = reply_target(adapters.call, token, key, message)
        return reply_draft(key, message, recipient, subject)

    return live_read(
        request,
        db,
        identity,
        "google",
        "gmail",
        GMAIL[0],
        "email_draft_generated",
        "email",
        prepare,
    )


@router.get("/{provider}/calendar/availability")
def availability(
    provider: Provider,
    starts_at: AwareDatetime,
    ends_at: AwareDatetime,
    request: Request,
    db: Db,
    identity: CurrentIdentity,
    exclude: RemoteKey | None = None,
):
    if not timedelta() < ends_at - starts_at <= timedelta(days=14):
        raise HTTPException(422, "Choose an availability interval of up to 14 days.")
    busy = live_read(
        request,
        db,
        identity,
        provider,
        RESOURCE_APPLICATIONS[provider, "calendar"],
        CALENDAR if provider == "google" else "Calendars.ReadWrite",
        "calendar_availability_checked",
        "calendar",
        lambda adapters, token: adapters.calendar_busy(
            provider,
            token,
            starts_at,
            ends_at,
            exclude=exclude,
        ),
    )
    return {"available": not busy, "busy": busy}


@router.get("/google/drive/files")
def files(
    request: Request,
    db: Db,
    identity: CurrentIdentity,
    q: str = Query(default="", max_length=160),
    page: str = Query(default="", max_length=2000),
):
    return live_read(
        request,
        db,
        identity,
        "google",
        "google_drive",
        DRIVE_READ,
        "drive_files_retrieved",
        "external",
        lambda adapters, token: drive_list(adapters.call, token, q.strip(), page),
    )


@router.get("/google/drive/files/{key}/download")
def file_download(key: RemoteKey, request: Request, db: Db, identity: CurrentIdentity):
    content, media_type, filename = live_read(
        request,
        db,
        identity,
        "google",
        "google_drive",
        DRIVE_READ,
        "drive_document_retrieved",
        "external",
        lambda adapters, token: drive_download(adapters.call, adapters.fetch_bytes, token, key),
    )
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{provider}/records/{resource}")
def read(
    provider: Provider,
    resource: Resource,
    request: Request,
    db: Db,
    identity: CurrentIdentity,
    q: str = Query(default="", max_length=160),
):
    application = RESOURCE_APPLICATIONS[provider, resource]
    mail = resource == "inbox"
    target = (
        (GMAIL[0] if mail else CALENDAR)
        if provider == "google"
        else ("Mail.Read" if mail else "Calendars.ReadWrite")
    )
    q = q.strip()
    if q and not mail:
        raise HTTPException(422, "Search is available for email messages.")
    return live_read(
        request,
        db,
        identity,
        provider,
        application,
        target,
        ("email_searched" if q else "email_retrieved") if mail else "calendar_retrieved",
        "email" if mail else "calendar",
        lambda adapters, token: (
            adapters.inbox(provider, token, q)
            if mail
            else adapters.calendar(provider, token, datetime.now(UTC))
        ),
    )


@router.get("/approvals")
def approvals(db: Db, identity: CurrentIdentity):
    return [
        render(row)
        for row in db.scalars(
            scoped(identity)
            .order_by(
                LiveApproval.created_at.desc(),
                LiveApproval.id.desc(),
            )
            .limit(50)
        )
    ]


@router.post("/{provider}/propose", dependencies=origin, status_code=201)
def propose(provider: Provider, data: Proposal, db: Db, identity: CurrentIdentity):
    business_approver(identity)
    resource = "inbox" if isinstance(data.payload, EmailWrite) else "calendar"
    application = RESOURCE_APPLICATIONS[provider, resource]
    snapshot = require(
        db, identity, live_keys(application, data.payload), "Prepare a live operation for review."
    )
    row = connected(db, identity, provider, application)
    return create_live(db, identity, row, data, provider, snapshot)


def create_live(
    db,
    identity,
    row,
    data,
    provider,
    snapshot,
    *,
    supersedes_id=None,
    workflow_id=None,
    commit=True,
):
    payload = data.payload.model_dump(mode="json", exclude_none=True)
    fingerprint = sha256(
        json.dumps(
            [str(row.id), provider, payload],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    key = db.scalar(
        insert(LiveApproval)
        .values(
            workspace_id=identity.workspace.id,
            owner_id=identity.user.id,
            request_id=data.request_id,
            provider=provider,
            account=row.label,
            connection_id=row.id,
            payload=payload,
            fingerprint=fingerprint,
            permission_versions=snapshot,
            supersedes_id=supersedes_id,
            status="pending",
        )
        .on_conflict_do_nothing(constraint="uq_live_approval_request")
        .returning(LiveApproval.id)
    )
    approval = (
        db.get(LiveApproval, key)
        if key
        else db.scalar(scoped(identity).where(LiveApproval.request_id == data.request_id))
    )
    if approval.fingerprint != fingerprint or approval.supersedes_id != supersedes_id:
        raise HTTPException(409, "This request ID already belongs to a different proposal.")
    if key:
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "live_action_proposed",
            approval_id=key,
            workflow_id=workflow_id,
            correlation_id=workflow_id,
            application=RESOURCE_APPLICATIONS[
                provider, "inbox" if payload["action"] == "send_email" else "calendar"
            ],
        )
    result = render(approval)
    if commit:
        db.commit()
    return result


def approval_keys(application, action, approval):
    return tuple(
        dict.fromkeys((*live_keys(application, action), *(approval.permission_versions or {})))
    )


@router.post("/approvals/{key}/edit", dependencies=origin, status_code=201)
def edit_live(key: UUID, data: Proposal, db: Db, identity: CurrentIdentity):
    business_approver(identity)
    guard(db, identity.workspace.id)
    old = db.scalar(scoped(identity).where(LiveApproval.id == key).with_for_update())
    if old is None:
        raise HTTPException(404, "Live approval unavailable.")
    payload = data.payload.model_dump(mode="json", exclude_none=True)
    replay = db.scalar(scoped(identity).where(LiveApproval.request_id == data.request_id))
    if replay:
        if replay.supersedes_id != key or replay.payload != payload:
            raise HTTPException(409, "This request ID already belongs to a different proposal.")
        return render(replay)
    if old.status != "pending" or old.created_at + LIFETIME <= datetime.now(UTC):
        raise HTTPException(409, "This approval is no longer pending.")
    if any(
        old.payload.get(field) != payload.get(field)
        for field in ("action", "event_id", "revision", "thread_id", "reply_message_id")
    ):
        raise HTTPException(422, "An edit must keep the original operation and event revision.")
    resource = "inbox" if isinstance(data.payload, EmailWrite) else "calendar"
    application = RESOURCE_APPLICATIONS[old.provider, resource]
    snapshot = require(
        db,
        identity,
        approval_keys(application, data.payload, old),
        "Revise the reviewed live action.",
    )
    connection = connected(db, identity, old.provider, application)
    if connection.id != old.connection_id or connection.label != old.account:
        raise HTTPException(409, "The connected account changed. Request a fresh review.")
    old.status = "superseded"
    return create_live(db, identity, connection, data, old.provider, snapshot, supersedes_id=key)


@router.post("/approvals/{key}/decision", dependencies=origin)
def decide(key: UUID, data: Decision, request: Request, db: Db, identity: CurrentIdentity):
    business_approver(identity)
    with dispatch_guard(db, identity.workspace.id):
        approval = db.scalar(scoped(identity).where(LiveApproval.id == key).with_for_update())
        if approval is None:
            raise HTTPException(404, "Live approval unavailable.")
        return decide_live(approval, key, data, request, db, identity)


def decide_live(approval, key, data, request, db, identity):
    if approval.fingerprint != data.fingerprint:
        raise HTTPException(409, "The proposal fingerprint does not match.")
    if approval.status in {"superseded", "expired"}:
        raise HTTPException(409, "This version is no longer eligible for approval.")
    if approval.status != "pending":
        if (approval.status == "rejected") != (data.decision == "reject"):
            raise HTTPException(409, "A different decision already exists.")
        return render(approval)
    resource = "inbox" if approval.payload["action"] == "send_email" else "calendar"
    application = RESOURCE_APPLICATIONS[approval.provider, resource]
    if approval.created_at + LIFETIME <= datetime.now(UTC):
        approval.status = "expired"
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "live_action_expired",
            approval_id=key,
            application=application,
        )
        db.commit()
        raise HTTPException(409, "This approval expired. Request a new review.")
    if data.decision == "reject":
        approval.status = "rejected"
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "live_action_rejected",
            approval_id=key,
            application=application,
        )
        result = render(approval)
        db.commit()
        return result

    adapters = request.app.state.providers
    action = actions.validate_python(approval.payload)
    provider = approval.provider
    is_mail = isinstance(action, EmailWrite)
    try:
        active = require(
            db,
            identity,
            approval_keys(application, action, approval),
            "Execute the reviewed live action.",
            request=False,
            lock=False,
        )
        if not verify_version(active, approval.permission_versions):
            raise HTTPException(409, "Permissions changed. Request a new review.")
    except HTTPException as exc:
        approval.status, approval.receipt = "failed", str(exc.detail)[:512]
        audit(
            db,
            identity.workspace.id,
            identity.user.id,
            "live_action_blocked",
            approval_id=key,
            application=application,
            error_code="access_denied",
        )
        db.commit()
        raise
    connection = connected(db, identity, provider, application)
    if connection.id != approval.connection_id or connection.label != approval.account:
        raise HTTPException(409, "The connected account changed. Create a new proposal.")
    target = (
        (GMAIL[1] if is_mail else CALENDAR)
        if provider == "google"
        else ("Mail.Send" if is_mail else "Calendars.ReadWrite")
    )
    required = (target,)
    if is_mail and action.thread_id:
        required += (GMAIL[0] if provider == "google" else "Mail.Read",)
    token = access_token(adapters, connection, required, db, identity)
    approval.status, approval.dispatch_at = "dispatching", datetime.now(UTC)
    workspace, user = identity.workspace.id, identity.user.id
    audit(db, workspace, user, "live_action_approved", application=application, approval_id=key)
    mode = "mock" if adapters.transport is not None else "live"
    audit(
        db,
        workspace,
        user,
        "live_action_dispatched",
        application=application,
        approval_id=key,
        mode=mode,
    )
    db.commit()

    denied = False
    try:
        receipt = (
            adapters.send(provider, token, action, key)
            if is_mail
            else adapters.event_write(
                provider,
                token,
                action,
                key,
            )
        )
        status = "sent"
    except ProviderError as exc:
        denied = exc.provider_status == 403
        status = "unknown" if exc.uncertain else "failed"
        receipt = (
            "Check the provider before creating another request."
            if exc.uncertain
            else str(exc.detail)
        )
    except HTTPException as exc:
        status, receipt = "failed", str(exc.detail)
    except (ValueError, KeyError, TypeError):
        status, receipt = "unknown", "Check the provider before creating another request."
    approval = db.get(LiveApproval, key, with_for_update=True)
    if not approval:
        raise HTTPException(409, "The local approval record is no longer available.")
    approval.status, approval.receipt = status, receipt[:512]
    operation = {
        "send_email": "email_sent",
        "create_event": "calendar_event_created",
        "update_event": "calendar_event_modified",
        "cancel_event": "calendar_event_cancelled",
    }
    outcome = "completed" if status == "sent" else "denied" if denied else status
    audit(
        db,
        workspace,
        user,
        operation[action.action],
        category="email" if is_mail else "calendar",
        status=outcome,
        application=application,
        mode=mode,
        approval_id=key,
        error_code={
            "failed": "provider_failed",
            "unknown": "provider_unconfirmed",
            "denied": "access_denied",
        }.get(outcome),
    )
    result = render(approval)
    db.commit()
    return result
