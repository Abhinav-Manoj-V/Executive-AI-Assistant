from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.productivity_schemas import EmailAddress, Title

Provider = Literal["google", "microsoft"]
Resource = Literal["inbox", "calendar"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StartAuth(Strict):
    purpose: Literal["connect", "signin", "signup", "link"]


RemoteKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9=_+/\-]{1,350}$")]


class EmailWrite(Strict):
    action: Literal["send_email"]
    recipient: EmailAddress
    subject: Title
    body: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    thread_id: RemoteKey | None = None
    reply_message_id: RemoteKey | None = None

    @model_validator(mode="after")
    def paired_reply(self):
        if bool(self.thread_id) != bool(self.reply_message_id):
            raise ValueError("A threaded reply needs both references.")
        return self

    @field_validator("subject")
    @classmethod
    def single_line(cls, value: str) -> str:
        if "\r" in value or "\n" in value:
            raise ValueError("Enter a single-line subject.")
        return value


class CalendarFields(Strict):
    title: Title
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    attendees: list[EmailAddress] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def time_order(self):
        if self.starts_at >= self.ends_at or (self.ends_at - self.starts_at).days > 14:
            raise ValueError("Choose a valid calendar interval.")
        return self


Revision = Annotated[str, StringConstraints(min_length=1, max_length=480, pattern=r"^[ -~]+$")]


class CreateEvent(CalendarFields):
    action: Literal["create_event"]


class ChangeEvent(CalendarFields):
    action: Literal["update_event"]
    event_id: RemoteKey
    revision: Revision


class RemoveEvent(Strict):
    action: Literal["cancel_event"]
    event_id: RemoteKey
    revision: Revision


LiveAction = Annotated[
    EmailWrite | CreateEvent | ChangeEvent | RemoveEvent, Field(discriminator="action")
]


class Proposal(Strict):
    request_id: UUID
    payload: LiveAction


class Decision(Strict):
    decision: Literal["approve", "reject"]
    fingerprint: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
