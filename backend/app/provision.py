import argparse
import re
from getpass import getpass
from uuid import UUID

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.identity_schemas import Role
from app.models import User, Workspace, WorkspaceMembership
from app.passwords import hash_password
from app.settings import Settings


def provision_member(
    db: Session,
    *,
    email: str,
    full_name: str,
    slug: str,
    workspace_name: str | None,
    role: Role,
    password: str | None,
    workspace_owner: bool = False,
) -> UUID:
    lookup = select(Workspace).where(Workspace.slug == slug)
    workspace = db.scalar(lookup.with_for_update() if workspace_owner else lookup)
    if workspace is None:
        if not workspace_name:
            raise ValueError("Supply --workspace-name to create the workspace.")
        workspace = Workspace(slug=slug, name=workspace_name)
        db.add(workspace)

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        if password is None or not 12 <= len(password) <= 128:
            raise ValueError("Choose a password with 12–128 characters.")
        user = User(email=email, full_name=full_name, password_hash=hash_password(password))
        db.add(user)

    db.flush()
    membership = db.get(WorkspaceMembership, (workspace.id, user.id))
    if membership is None:
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role=role))
    elif membership.role != role:
        raise ValueError("This account already has a different role in that workspace.")
    if workspace_owner:
        if role != "executive" or workspace.owner_id not in (None, user.id):
            raise ValueError(
                "Ownership can only be assigned to an Executive in an unowned workspace."
            )
        if workspace.owner_id is None:
            workspace.owner_id = user.id
            from app.identity_api import audit

            audit(db, workspace.id, user.id, "workspace_owner_assigned", actor_type="system")
    return workspace.id


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a local workspace account.")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--workspace-name")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", choices=["administrator", "executive"], required=True)
    parser.add_argument("--workspace-owner", action="store_true")
    args = parser.parse_args()
    email = args.email.strip().casefold()
    slug = args.workspace.strip().lower()
    name = args.name.strip()
    workspace_name = args.workspace_name.strip() if args.workspace_name else None
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        parser.error("Supply a valid email address.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 80:
        parser.error("Use a workspace slug made of letters, digits, and interior hyphens.")
    if not 1 <= len(name) <= 160 or (workspace_name and len(workspace_name) > 160):
        parser.error("Use names up to 160 characters.")
    settings = Settings()
    if settings.database_url is None or settings.auth_mode != "local":
        parser.error("Configure DATABASE_URL and enable AUTH_MODE=local before provisioning.")

    engine = create_engine(str(settings.database_url), hide_parameters=True)
    try:
        with Session(engine) as db:
            exists = db.scalar(select(User.id).where(User.email == email)) is not None
            password = None
            if not exists:
                password = getpass("Local password: ")
                if password != getpass("Confirm password: "):
                    parser.error("The passwords differ.")
            try:
                provision_member(
                    db,
                    email=email,
                    full_name=name,
                    slug=slug,
                    workspace_name=workspace_name,
                    role=args.role,
                    password=password,
                    workspace_owner=args.workspace_owner,
                )
            except ValueError as exc:
                parser.error(str(exc))
            db.commit()
    finally:
        engine.dispose()
    print("Local workspace membership is ready.")


if __name__ == "__main__":
    main()
