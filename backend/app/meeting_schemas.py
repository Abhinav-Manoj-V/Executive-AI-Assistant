from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

Visibility = Literal["private", "workspace"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Title = Name
SourceKind = Literal["notes", "transcript", "audio"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MeetingInput(Input):
    title: Title
    held_at: AwareDatetime
    series: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
        | None
    ) = None
    attendees: list[Name] = Field(default_factory=list, max_length=30)
    visibility: Visibility | None = None


class MeetingEdit(MeetingInput):
    revision: int = Field(ge=1)


class ReviewInput(Input):
    decision: Literal["approve", "reject"]
    title: Title | None = None
    due_at: AwareDatetime | None = None
    remind_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_decision(self):
        if self.decision == "approve" and self.title is None:
            raise ValueError("Confirm the task title before approval.")
        if self.decision == "reject" and any((self.title, self.due_at, self.remind_at)):
            raise ValueError("A rejection only requires the decision.")
        return self


class MeetingCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    held_at: datetime
    series: str | None
    attendees: list[str]
    visibility: Visibility
    revision: int
    can_edit: bool


class Evidence(BaseModel):
    text: str
    start_seconds: float | None = None
    end_seconds: float | None = None


class Summary(BaseModel):
    overview: list[int]
    discussions: list[int]
    decisions: list[int]


class ActionCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    line: int
    title: str
    explicit_owner: str | None
    explicit_due: str | None
    status: Literal["pending", "converted", "rejected"]
    task_id: UUID | None
    task_status: Literal["pending", "completed"] | None
    reminder_id: UUID | None


class SourceCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: SourceKind
    byte_count: int
    created_at: datetime
    consent_at: datetime | None
    state: Literal["queued", "processing", "ready", "failed"]
    error: str | None
    language: str | None
    lines: list[Evidence] | None
    summary: Summary | None
    actions: list[ActionCard]


class MeetingDetail(MeetingCard):
    sources: list[SourceCard]
