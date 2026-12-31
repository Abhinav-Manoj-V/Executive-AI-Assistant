import re
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.identity_schemas import is_account_email
from app.models import User, Workspace, WorkspaceMembership
from app.passwords import hash_password
from app.settings import Settings


def check_new_password(password: str, confirmation: str, email: str) -> None:
    if password != confirmation:
        raise HTTPException(422, "The passwords do not match.")
    if len(password) < 15 or not password.strip():
        raise HTTPException(422, "Use a password of at least 15 characters.")
    normalized = password.casefold().strip()
    common = {
        "correct horse battery staple",
        "letmeinletmeinletmein",
        "iloveyouiloveyou",
        "qwertyuiopasdfgh",
    }
    if (
        normalized in common
        or normalized in {email, email.partition("@")[0]}
        or re.fullmatch(r"(?:password|qwerty|1234567890)[\d!@#$%]*", normalized)
        or len(set(normalized)) < 4
    ):
        raise HTTPException(422, "Choose a less predictable password or passphrase.")


def local_account_mail_available(settings: Settings, user: User) -> bool:
    return (
        settings.auth_mode == "local"
        and settings.account_mail_port is not None
        and user.password_hash is not None
        and user.email.rpartition("@")[2] == "example.test"
        and is_account_email(user.email)
    )


def duplicate_registration() -> HTTPException:
    return HTTPException(409, "An application account already uses this email. Try signing in.")


def create_personal_account(
    db: Session, *, email: str, full_name: str, password: str | None
) -> WorkspaceMembership:
    if not is_account_email(email):
        raise HTTPException(422, "Enter a valid personal or professional email address.")
    if db.scalar(select(User.id).where(func.lower(User.email) == email).limit(1)):
        raise duplicate_registration()

    user = User(
        id=uuid4(),
        email=email,
        full_name=full_name,
        password_hash=hash_password(password) if password is not None else None,
        setup_pending=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise duplicate_registration() from None
        raise

    workspace = Workspace(
        id=uuid4(),
        slug=f"personal-{user.id.hex}",
        name=f"{full_name[:138]}’s executive workspace",
        owner_id=user.id,
    )
    db.add(workspace)
    db.flush()
    member = WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="executive")
    db.add(member)
    return member


def initial_membership(db: Session, user_id: UUID) -> WorkspaceMembership | None:
    return db.scalar(
        select(WorkspaceMembership)
        .join(Workspace)
        .where(WorkspaceMembership.user_id == user_id)
        .order_by(Workspace.slug)
        .limit(1)
    )
