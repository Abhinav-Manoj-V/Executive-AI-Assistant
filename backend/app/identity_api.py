import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.accounts import (
    check_new_password,
    create_personal_account,
    initial_membership,
    local_account_mail_available,
)
from app.audit import ADMIN_CATEGORIES, APPLICATIONS, audit, category_expression
from app.identity_schemas import (
    AuditEntry,
    Dashboard,
    LoginInput,
    PasswordChangeInput,
    PolicyInput,
    Profile,
    ProfileInput,
    RegisterInput,
    SettingsInput,
    Visibility,
    WorkspaceCard,
    WorkspaceSwitch,
    normalize_email,
)
from app.models import AuditEvent, LoginSession, User, Workspace, WorkspaceMembership
from app.passwords import hash_password, verify_password

COOKIE_NAME = "executive_session"
SESSION_LIFETIME = timedelta(hours=12)
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LIMIT = 5
router = APIRouter(prefix="/api/v1")
security_log = logging.getLogger("app.security")


def database(request: Request) -> Iterator[Session]:
    if request.app.state.engine is None:
        raise HTTPException(503, "Database is unavailable.")
    with Session(request.app.state.engine) as session:
        yield session


Db = Annotated[Session, Depends(database)]


def same_origin(request: Request) -> None:
    if request.headers.get("origin") != request.app.state.settings.frontend_origin:
        raise HTTPException(403, "Request origin is not allowed.")


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Identity:
    login: LoginSession
    user: User
    member: WorkspaceMembership
    workspace: Workspace


def current_identity(request: Request, db: Db) -> Identity:
    return resolve_identity(request, db, lock=request.method != "GET")


def resolve_identity(request: Request, db: Db, *, lock: bool) -> Identity:
    token = request.cookies.get(COOKIE_NAME)
    if not token or len(token) != 43:
        raise HTTPException(401, "Sign in to continue.")

    query = (
        select(LoginSession, User, WorkspaceMembership, Workspace)
        .join(User, User.id == LoginSession.user_id)
        .join(
            WorkspaceMembership,
            (WorkspaceMembership.workspace_id == LoginSession.workspace_id)
            & (WorkspaceMembership.user_id == LoginSession.user_id),
        )
        .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
        .where(
            LoginSession.token_hash == digest(token),
            LoginSession.expires_at > datetime.now(UTC),
            LoginSession.credential_version == User.credential_version,
        )
    )
    if lock:
        query = query.with_for_update(of=LoginSession)
    row = db.execute(query).one_or_none()
    if row is None:
        raise HTTPException(401, "Sign in to continue.")
    return Identity(*row)


CurrentIdentity = Annotated[Identity, Depends(current_identity)]


def audit_request_failure(request: Request, status: int, recorded: set[str]) -> None:
    denied = status in (401, 403)
    outcome = "denied" if denied else "failed"
    if outcome in recorded or (status == 409 and recorded & {"expired", "denied", "failed"}):
        return
    engine = request.app.state.engine
    if engine is not None and status != 401 and request.scope.get("route") is not None:
        try:
            with Session(engine) as db:
                identity = resolve_identity(request, db, lock=False)
                action = "authorization_denied" if denied else "operation_failed"
                category = "security" if denied else "other"
                target = request.path_params.get("application") or request.path_params.get(
                    "provider"
                )
                if target not in APPLICATIONS:
                    route = getattr(request.scope["route"], "path", "")
                    target = next(
                        (
                            value
                            for prefix, value in (
                                ("/api/v1/productivity/mail", "mock_mail"),
                                ("/api/v1/productivity/events", "mock_calendar"),
                                ("/api/v1/assistant", "assistant"),
                                ("/api/v1/meetings", "meetings"),
                                ("/api/v1/documents", "knowledge"),
                                ("/api/v1/workflows", "workflows"),
                            )
                            if route.startswith(prefix)
                        ),
                        None,
                    )
                if request.url.path == "/api/v1/auth/register" and not denied:
                    action, category = "registration_rejected", "account"
                audit(
                    db,
                    identity.workspace.id,
                    identity.user.id,
                    action,
                    category=category,
                    status=outcome,
                    application=target,
                    error_code={
                        403: "access_denied",
                        404: "not_available",
                        409: "conflict",
                        422: "invalid_request",
                    }.get(status, "operation_failed"),
                )
                db.commit()
                return
        except HTTPException:
            pass
        except SQLAlchemyError:
            security_log.warning("request_audit_unavailable")
    if denied:
        security_log.warning("account_access_denied status=%s", status)


def reject_login() -> HTTPException:
    return HTTPException(401, "Sign-in failed. Check your credentials or try again later.")


@router.post("/auth/login", status_code=204, dependencies=[Depends(same_origin)])
def login(payload: LoginInput, request: Request, response: Response, db: Db) -> None:
    if request.app.state.settings.auth_mode != "local":
        raise HTTPException(403, "Local sign-in is disabled.")

    user = db.scalar(select(User).where(User.email == payload.email).with_for_update())
    if user is None:
        verify_password(payload.password, None)
        raise reject_login()

    now = datetime.now(UTC)
    within_window = user.last_failed_at is not None and now - user.last_failed_at < LOGIN_WINDOW
    member = initial_membership(db, user.id)
    if within_window and user.failed_logins >= LOGIN_LIMIT:
        verify_password(payload.password, None)
        if member is not None:
            audit(
                db,
                member.workspace_id,
                user.id,
                "sign_in_locked",
                category="account",
                status="denied",
                error_code="access_denied",
            )
            db.commit()
        raise reject_login()
    if not verify_password(payload.password, user.password_hash):
        user.failed_logins = user.failed_logins + 1 if within_window else 1
        user.last_failed_at = now
        if member is not None:
            audit(db, member.workspace_id, user.id, "sign_in_failed")
        db.commit()
        raise reject_login()

    if member is None:
        raise reject_login()

    user.failed_logins = 0
    user.last_failed_at = None
    issue_session(db, request, response, member, now, user.credential_version)


@router.post("/auth/register", status_code=201, dependencies=[Depends(same_origin)])
def register(payload: RegisterInput, request: Request, response: Response, db: Db) -> dict:
    if request.app.state.settings.auth_mode != "local":
        raise HTTPException(403, "Local registration is disabled.")
    email = normalize_email(payload.email)
    password = payload.password.get_secret_value()
    check_new_password(password, payload.password_confirmation.get_secret_value(), email)
    member = create_personal_account(
        db, email=email, full_name=payload.full_name, password=password
    )
    audit(db, member.workspace_id, member.user_id, "account_registered")
    issue_session(db, request, response, member, datetime.now(UTC), 0)
    return {"destination": "/setup"}


def issue_session(
    db: Session,
    request: Request,
    response: Response,
    member: WorkspaceMembership,
    now: datetime,
    credential_version: int,
    *,
    action: str = "signed_in",
) -> None:
    # Registration inserts the owner membership before its session references it.
    db.flush()
    stale_cookie = request.cookies.get(COOKIE_NAME)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    if stale_cookie and len(stale_cookie) == 43:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(stale_cookie)))
    token = token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=digest(token),
            workspace_id=member.workspace_id,
            user_id=member.user_id,
            expires_at=now + SESSION_LIFETIME,
            credential_version=credential_version,
        )
    )
    audit(db, member.workspace_id, member.user_id, action)
    db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
    )


@router.post("/auth/logout", status_code=204, dependencies=[Depends(same_origin)])
def logout(response: Response, db: Db, identity: CurrentIdentity) -> None:
    audit(db, identity.workspace.id, identity.user.id, "signed_out")
    db.delete(identity.login)
    db.commit()
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="lax")


@router.post("/workspaces/switch", status_code=204, dependencies=[Depends(same_origin)])
def switch_workspace(payload: WorkspaceSwitch, db: Db, identity: CurrentIdentity) -> None:
    if db.get(WorkspaceMembership, (payload.workspace_id, identity.user.id)) is None:
        raise HTTPException(403, "Workspace is unavailable to your account.")
    if payload.workspace_id != identity.workspace.id:
        identity.login.workspace_id = payload.workspace_id
        audit(db, payload.workspace_id, identity.user.id, "workspace_opened")
        db.commit()


def current_account_identity(request: Request, db: Db) -> Identity:
    identity = resolve_identity(request, db, lock=False)
    # Credential operations acquire the account lock before the session lock.
    db.scalar(
        select(User)
        .where(User.id == identity.user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return resolve_identity(request, db, lock=True)


CurrentAccount = Annotated[Identity, Depends(current_account_identity)]


@router.post("/me/settings", status_code=204, dependencies=[Depends(same_origin)])
def save_settings(payload: SettingsInput, db: Db, identity: CurrentAccount) -> None:
    if payload.timezone != identity.user.timezone:
        identity.user.timezone = payload.timezone
        audit(db, identity.workspace.id, identity.user.id, "settings_updated")
        db.commit()


@router.post("/me/profile", status_code=204, dependencies=[Depends(same_origin)])
def save_profile(payload: ProfileInput, db: Db, identity: CurrentAccount) -> None:
    if payload.full_name != identity.user.full_name:
        identity.user.full_name = payload.full_name
        audit(db, identity.workspace.id, identity.user.id, "profile_updated")
        db.commit()


@router.post("/me/password", status_code=204, dependencies=[Depends(same_origin)])
def change_password(
    payload: PasswordChangeInput,
    request: Request,
    response: Response,
    db: Db,
    identity: CurrentAccount,
) -> None:
    user = identity.user
    if user.password_hash is None:
        raise HTTPException(409, "This account signs in through Google.")
    now = datetime.now(UTC)
    within_window = user.last_failed_at is not None and now - user.last_failed_at < LOGIN_WINDOW
    if within_window and user.failed_logins >= LOGIN_LIMIT:
        raise HTTPException(429, "Too many password attempts. Try again later.")
    current = payload.current_password.get_secret_value()
    if not verify_password(current, user.password_hash):
        user.failed_logins = user.failed_logins + 1 if within_window else 1
        user.last_failed_at = now
        audit(db, identity.workspace.id, user.id, "password_change_failed")
        db.commit()
        raise HTTPException(403, "The current password is incorrect.")
    password = payload.password.get_secret_value()
    check_new_password(password, payload.password_confirmation.get_secret_value(), user.email)
    if current == password:
        raise HTTPException(422, "Choose a different password.")
    user.password_hash = hash_password(password)
    user.credential_version += 1
    user.failed_logins = 0
    user.last_failed_at = None
    issue_session(
        db,
        request,
        response,
        identity.member,
        now,
        user.credential_version,
        action="password_changed",
    )


def apply_meeting_policy(db: Session, identity: Identity, visibility: Visibility) -> bool:
    if identity.member.role != "administrator":
        raise HTTPException(403, "Administrator access is required.")
    workspace = db.scalar(
        select(Workspace)
        .where(Workspace.id == identity.workspace.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if workspace is None:
        raise HTTPException(404, "Workspace unavailable.")
    if workspace.meeting_visibility == visibility:
        return False
    workspace.meeting_visibility = visibility
    audit(db, workspace.id, identity.user.id, "policy_updated")
    return True


@router.post("/workspace/policy", status_code=204, dependencies=[Depends(same_origin)])
def save_policy(payload: PolicyInput, db: Db, identity: CurrentIdentity) -> None:
    if apply_meeting_policy(db, identity, payload.meeting_visibility):
        db.commit()


@router.get("/dashboard", response_model=Dashboard)
def dashboard(request: Request, db: Db, identity: CurrentIdentity) -> Dashboard:
    workspace_id = identity.workspace.id
    memberships = db.execute(
        select(Workspace.id, Workspace.name, WorkspaceMembership.role, Workspace.owner_id)
        .join(WorkspaceMembership)
        .where(WorkspaceMembership.user_id == identity.user.id)
        .order_by(Workspace.name, Workspace.id)
    )
    count = db.scalar(
        select(func.count())
        .select_from(WorkspaceMembership)
        .where(WorkspaceMembership.workspace_id == workspace_id)
    )
    activity = None
    if identity.member.role == "administrator":
        rows = db.execute(
            select(AuditEvent, User.full_name)
            .outerjoin(User, User.id == AuditEvent.actor_id)
            .where(
                AuditEvent.workspace_id == workspace_id, category_expression().in_(ADMIN_CATEGORIES)
            )
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .limit(12)
        )
        activity = [
            AuditEntry(
                id=event.id, actor_name=actor, action=event.action, created_at=event.created_at
            )
            for event, actor in rows
        ]

    return Dashboard(
        user=Profile(
            full_name=identity.user.full_name,
            email=identity.user.email,
            timezone=identity.user.timezone,
            setup_pending=identity.user.setup_pending,
            onboarding_step=identity.user.onboarding_step,
            has_password=identity.user.password_hash is not None,
            local_email_verified=identity.user.email_verified_at is not None,
            local_account_mail=local_account_mail_available(
                request.app.state.settings, identity.user
            ),
        ),
        active_workspace=WorkspaceCard(
            id=workspace_id,
            name=identity.workspace.name,
            role=identity.member.role,
            is_owner=identity.workspace.owner_id == identity.user.id,
        ),
        workspaces=[
            WorkspaceCard(id=id_, name=name, role=role, is_owner=owner_id == identity.user.id)
            for id_, name, role, owner_id in memberships
        ],
        member_count=count or 0,
        meeting_visibility=identity.workspace.meeting_visibility,
        audit_events=activity,
    )
