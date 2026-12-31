from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.capabilities import CAPABILITIES, LIFETIME, guard, is_owner
from app.capability_models import CapabilityGrant, CapabilityRequest
from app.identity_api import CurrentIdentity, Db, audit, same_origin

router = APIRouter(prefix="/api/v1/permissions")


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["grant", "deny", "revoke"]
    request_id: UUID | None = None
    workspace_id: UUID | None = None


def pending_status(row, now):
    if row.status == "pending" and row.created_at + LIFETIME <= now:
        return "expired"
    return row.status


@router.get("")
def permissions(db: Db, identity: CurrentIdentity):
    workspace_id = identity.workspace.id
    grants = {
        row.capability: row
        for row in db.scalars(
            select(CapabilityGrant).where(CapabilityGrant.workspace_id == workspace_id)
        )
    }
    now = datetime.now(UTC)
    history = list(
        db.scalars(
            select(CapabilityRequest)
            .where(CapabilityRequest.workspace_id == workspace_id)
            .order_by(CapabilityRequest.created_at.desc())
            .limit(100)
        )
    )
    if not is_owner(identity):
        history = [row for row in history if row.requested_by == identity.user.id]
    return {
        "workspace_id": workspace_id,
        "can_manage": is_owner(identity),
        "permissions": [
            {
                "key": key,
                "name": name,
                "application": app,
                "purpose": purpose,
                "status": grants[key].status if key in grants else "not_granted",
                "granted_at": grants[key].granted_at if key in grants else None,
                "revoked_at": grants[key].revoked_at if key in grants else None,
            }
            for key, (name, app, purpose) in CAPABILITIES.items()
        ],
        "requests": [
            {
                "id": row.id,
                "capability": row.capability,
                "reason": row.reason,
                "status": pending_status(row, now),
                "created_at": row.created_at,
                "decided_at": row.decided_at,
            }
            for row in history
        ],
    }


@router.post("/{key}", dependencies=[Depends(same_origin)])
def decide_permission(key: str, data: Decision, db: Db, identity: CurrentIdentity):
    if not is_owner(identity):
        raise HTTPException(403, "Only the workspace owner can manage assistant permissions.")
    if key not in CAPABILITIES:
        raise HTTPException(404, "Unknown capability.")
    workspace = identity.workspace.id
    if data.workspace_id is not None and data.workspace_id != workspace:
        raise HTTPException(
            409, "The active workspace changed. Reload before reviewing permissions."
        )
    guard(db, workspace)
    now = datetime.now(UTC)
    row = db.scalar(
        select(CapabilityRequest).where(
            CapabilityRequest.workspace_id == workspace,
            CapabilityRequest.capability == key,
            CapabilityRequest.status == "pending",
        )
    )
    if data.request_id is not None and (
        not row or row.id != data.request_id or pending_status(row, now) != "pending"
    ):
        raise HTTPException(409, "This permission request is no longer pending.")
    grant = db.get(CapabilityGrant, (workspace, key))
    status = {"grant": "granted", "deny": "denied", "revoke": "revoked"}[data.decision]
    created = grant is None
    if grant is None:
        grant = CapabilityGrant(workspace_id=workspace, capability=key, status=status, version=1)
        db.add(grant)
    elif grant.status != status:
        grant.version += 1
    changed = grant.status != status or grant.granted_at is None and status == "granted"
    grant.status = status
    if status == "granted" and changed:
        grant.granted_at = now
    if status == "revoked" and (grant.revoked_at is None or changed):
        grant.revoked_at = now
    if row:
        row.status = "expired" if pending_status(row, now) == "expired" else status
        row.decided_at = now
    if created or changed or row:
        audit(
            db,
            workspace,
            identity.user.id,
            f"capability_{status}",
            permission=key,
            resource_id=row.id if row else None,
        )
    db.commit()
    return {"status": status}
