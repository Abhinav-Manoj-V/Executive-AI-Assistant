from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from secrets import compare_digest, token_urlsafe
from smtplib import SMTP, SMTPException
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.accounts import check_new_password, initial_membership, local_account_mail_available
from app.identity_api import (
    CurrentAccount,
    Db,
    audit,
    digest,
    resolve_identity,
    same_origin,
    security_log,
)
from app.identity_schemas import normalize_email
from app.models import AccountLink, User
from app.passwords import hash_password
from app.settings import Settings

Purpose = Literal["verify", "reset"]
TOKEN_LIFETIMES = {"verify": timedelta(minutes=30), "reset": timedelta(minutes=15)}
REQUEST_INTERVAL = timedelta(minutes=1)
router = APIRouter(prefix="/api/v1", dependencies=[Depends(same_origin)])


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)


class LinkInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class ResetInput(LinkInput):
    password: SecretStr = Field(min_length=1, max_length=128)
    password_confirmation: SecretStr = Field(min_length=1, max_length=128)


def send_link(settings: Settings, email: str, purpose: Purpose, token: str) -> None:
    path = "/verify-email" if purpose == "verify" else "/reset-password"
    action = "Verify your local email" if purpose == "verify" else "Reset your application password"
    delivery = EmailMessage()
    delivery["From"] = "Executive AI Assistant <accounts@example.test>"
    delivery["To"] = email
    delivery["Subject"] = action
    delivery.set_content(
        f"{action} using this one-time link:\n\n"
        f"{settings.frontend_origin}{path}#token={token}\n\n"
        "Ignore this message if you did not request it. This mailbox is for local test accounts."
    )
    with SMTP("127.0.0.1", settings.account_mail_port, timeout=3) as smtp:
        smtp.send_message(delivery)


def deliver(engine: Engine, settings: Settings, email: str, purpose: Purpose) -> None:
    try:
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == email).with_for_update())
            if user is None or not local_account_mail_available(settings, user):
                return
            if (user.email_verified_at is None) != (purpose == "verify"):
                return
            member = initial_membership(db, user.id)
            if member is None:
                return
            now = datetime.now(UTC)
            link = db.get(AccountLink, (user.id, purpose))
            if link and now - link.issued_at < REQUEST_INTERVAL:
                return

            token = token_urlsafe(32)
            if link is None:
                link = AccountLink(user_id=user.id, purpose=purpose)
                db.add(link)
            link.token_hash = digest(token)
            link.credential_version = user.credential_version
            link.issued_at = now
            link.expires_at = now + TOKEN_LIFETIMES[purpose]
            link.used_at = None
            audit(db, member.workspace_id, user.id, f"email_{purpose}_requested")
            db.commit()

        send_link(settings, email, purpose, token)
    except (OSError, SMTPException, SQLAlchemyError):
        security_log.warning("local_account_link_delivery_failed purpose=%s", purpose)


def link_error() -> HTTPException:
    return HTTPException(400, "This link is invalid or expired. Request a new link.")


def check_link(
    db: Session, user: User, purpose: Purpose, token_hash: str, now: datetime
) -> AccountLink:
    link = db.get(AccountLink, (user.id, purpose))
    if (
        link is None
        or not compare_digest(link.token_hash, token_hash)
        or link.credential_version != user.credential_version
        or link.used_at is not None
        or link.expires_at <= now
    ):
        raise link_error()
    return link


@router.post("/me/email-verification/request", status_code=202)
def request_verification(request: Request, db: Db, background: BackgroundTasks) -> None:
    identity = resolve_identity(request, db, lock=False)
    settings = request.app.state.settings
    if not local_account_mail_available(settings, identity.user):
        raise HTTPException(
            403, "Local email verification is available for configured test accounts."
        )
    background.add_task(deliver, request.app.state.engine, settings, identity.user.email, "verify")


@router.post("/me/email-verification/confirm", status_code=204)
def confirm_verification(
    payload: LinkInput, request: Request, db: Db, identity: CurrentAccount
) -> None:
    if not local_account_mail_available(request.app.state.settings, identity.user):
        raise link_error()
    now = datetime.now(UTC)
    link = check_link(db, identity.user, "verify", digest(payload.token), now)
    link.used_at = now
    identity.user.email_verified_at = now
    audit(db, identity.workspace.id, identity.user.id, "local_email_verified")
    db.commit()


@router.post("/auth/password-reset/request", status_code=202)
def request_reset(payload: EmailInput, request: Request, background: BackgroundTasks) -> None:
    settings = request.app.state.settings
    email = normalize_email(payload.email)
    if settings.account_mail_port is not None and request.app.state.engine is not None:
        background.add_task(deliver, request.app.state.engine, settings, email, "reset")


@router.post("/auth/password-reset/confirm", status_code=204)
def confirm_reset(payload: ResetInput, request: Request, db: Db) -> None:
    token_hash = digest(payload.token)
    user_id: UUID | None = db.scalar(
        select(AccountLink.user_id).where(
            AccountLink.token_hash == token_hash, AccountLink.purpose == "reset"
        )
    )
    settings = request.app.state.settings
    user = db.get(User, user_id) if user_id else None
    if (
        user is None
        or user.email_verified_at is None
        or not local_account_mail_available(settings, user)
    ):
        raise link_error()
    check_link(db, user, "reset", token_hash, datetime.now(UTC))
    email = user.email
    db.rollback()
    password = payload.password.get_secret_value()
    check_new_password(password, payload.password_confirmation.get_secret_value(), email)
    password_hash = hash_password(password)

    # Revalidate under the account lock after hashing so concurrent claims serialize
    # without keeping the lock during password derivation.
    user = db.get(User, user_id, with_for_update=True)
    if (
        user is None
        or user.email != email
        or user.email_verified_at is None
        or not local_account_mail_available(settings, user)
    ):
        raise link_error()
    now = datetime.now(UTC)
    link = check_link(db, user, "reset", token_hash, now)
    member = initial_membership(db, user.id)
    if member is None:
        raise link_error()
    user.password_hash = password_hash
    user.credential_version += 1
    user.last_failed_at = None
    user.failed_logins = 0
    link.used_at = now
    audit(db, member.workspace_id, user.id, "password_reset")
    db.commit()
