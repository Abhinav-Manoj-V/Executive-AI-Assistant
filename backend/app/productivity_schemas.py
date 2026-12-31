from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.identity_schemas import Visibility
from app.meeting_schemas import MeetingEdit

EmailAddress = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$"
    ),
]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Priority = Literal["low", "normal", "high"]
TaskStatus = Literal["pending", "completed"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PrivacyChange(StrictInput):
    action: Literal["set_meeting_visibility"]
    meeting_visibility: Visibility


class SendEmail(StrictInput):
    action: Literal["send_email"]
    recipient: EmailAddress
    subject: Title
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    reply_to_id: UUID | None = None


class EventFields(StrictInput):
    title: Title
    starts_at: datetime
    ends_at: datetime
    attendees: list[EmailAddress] = Field(default_factory=list, max_length=25)
    all_day: bool = False


class CreateEvent(EventFields):
    action: Literal["create_event"]


class UpdateEvent(EventFields):
    action: Literal["update_event"]
    event_id: UUID
    revision: int = Field(gt=0)


class CancelEvent(StrictInput):
    action: Literal["cancel_event"]
    event_id: UUID
    revision: int = Field(gt=0)
    title: Title | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    attendees: list[EmailAddress] = Field(default_factory=list, max_length=25)


class DeleteTask(StrictInput):
    action: Literal["delete_task"]
    task_id: UUID
    revision: int = Field(gt=0)
    title: Title | None = None
    reminder_count: int = Field(default=0, ge=0)


class EditMeeting(MeetingEdit):
    action: Literal["edit_meeting"]
    meeting_id: UUID


class DocumentAction(StrictInput):
    document_id: UUID
    revision: int = Field(gt=0)
    title: Title | None = None


class DeleteDocument(DocumentAction):
    action: Literal["delete_document"]


class ShareDocument(DocumentAction):
    action: Literal["share_document"]


Action = Annotated[
    PrivacyChange
    | SendEmail
    | CreateEvent
    | UpdateEvent
    | CancelEvent
    | DeleteTask
    | EditMeeting
    | DeleteDocument
    | ShareDocument,
    Field(discriminator="action"),
]


class TaskInput(StrictInput):
    title: Title
    priority: Priority = "normal"
    status: TaskStatus = "pending"
    due_at: datetime | None = None
    email_id: UUID | None = None


class TaskUpdate(TaskInput):
    revision: int = Field(gt=0)


class ReminderInput(StrictInput):
    title: Title
    due_at: datetime
    task_id: UUID | None = None
    dismissed: bool = False


class MailCard(ReadModel):
    id: UUID
    direction: Literal["inbox", "sent"]
    sender: str
    recipient: str
    subject: str
    important: bool
    created_at: datetime


class ThreadMessage(MailCard):
    body: str


class MailDetail(ThreadMessage):
    summary: str
    thread: list[ThreadMessage]


class EventCard(ReadModel):
    id: UUID
    title: str
    starts_at: datetime
    ends_at: datetime
    attendees: list[str]
    all_day: bool
    revision: int
    cancelled: bool


class TaskCard(ReadModel):
    id: UUID
    title: str
    priority: Priority
    status: TaskStatus
    due_at: datetime | None
    email_id: UUID | None
    revision: int


class ReminderCard(ReadModel):
    id: UUID
    title: str
    due_at: datetime
    task_id: UUID | None
    dismissed: bool


class Slot(StrictInput):
    starts_at: datetime
    ends_at: datetime


class Availability(BaseModel):
    conflicts: list[EventCard]
    suggestions: list[Slot]


class ProductivityStatus(BaseModel):
    important_emails: int
    today_events: list[EventCard]
    pending_tasks: int
    overdue_tasks: int
    due_reminders: int
