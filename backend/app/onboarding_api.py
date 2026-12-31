from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.identity_api import CurrentAccount, Db, audit, same_origin

router = APIRouter(prefix="/api/v1/onboarding")


class Move(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: Literal[0, 1, 2, 3]


@router.post("/step", dependencies=[Depends(same_origin)])
def move(payload: Move, db: Db, identity: CurrentAccount) -> dict:
    user = identity.user
    if not user.setup_pending or payload.step == user.onboarding_step:
        return {"step": user.onboarding_step, "pending": user.setup_pending}
    if abs(payload.step - user.onboarding_step) != 1:
        raise HTTPException(409, "Finish the current onboarding step first.")

    user.onboarding_step = payload.step
    if payload.step == 3:
        user.setup_pending = False
        user.onboarding_completed_at = datetime.now(UTC)
        audit(db, identity.workspace.id, user.id, "onboarding_completed")
    db.commit()
    return {"step": payload.step, "pending": payload.step != 3}
