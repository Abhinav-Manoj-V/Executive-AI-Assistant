from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.approvals import stored_action
from app.capabilities import LIFETIME
from app.identity_schemas import Visibility
from app.knowledge_schemas import Citation
from app.models import ActionApproval
from app.productivity_schemas import Action

MessageKind = Literal["user", "answer", "clarification", "proposal"]
ApprovalStatus = Literal["pending", "approved", "rejected", "superseded", "expired", "failed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyToolInput(StrictModel):
    pass


class MeetingVisibilityInput(StrictModel):
    meeting_visibility: Visibility


class SendMessage(StrictModel):
    request_id: UUID
    content: str = Field(min_length=1, max_length=2500)
    provider: Literal["mock", "google", "microsoft"] = "mock"
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ApprovalDecision(StrictModel):
    decision: Literal["approve", "reject"]


class ConversationCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    updated_at: datetime


class MessageCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citations: list[Citation] = Field(default_factory=list)

    id: UUID
    kind: MessageKind
    ordinal: int
    content: str
    created_at: datetime


class ApprovalCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: str
    proposal: Action
    meeting_visibility: Visibility | None
    status: ApprovalStatus
    supersedes_id: UUID | None
    result: str | None
    created_at: datetime


def approval_card(row: ActionApproval) -> ApprovalCard:
    return ApprovalCard(
        id=row.id,
        action=row.action,
        proposal=stored_action(row),
        meeting_visibility=row.payload.get("meeting_visibility"),
        status=row.resolution
        or (
            "expired"
            if row.status == "pending" and row.created_at + LIFETIME <= datetime.now(UTC)
            else row.status
        ),
        supersedes_id=row.supersedes_id,
        result=row.result or row.resolution_detail,
        created_at=row.created_at,
    )


class ConversationDetail(ConversationCard):
    messages: list[MessageCard]
    approvals: list[ApprovalCard]
