from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TextQuery = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
InternalKind = Literal["email", "meeting_transcript", "meeting_summary", "conversation"]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: TextQuery


class ImportSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: InternalKind
    source_id: UUID
    visibility: Literal["private", "workspace"] = "private"


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class DocumentCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    kind: str
    visibility: str
    state: str
    revision: int
    created_at: datetime
    error: str | None


class Citation(BaseModel):
    document_id: UUID
    chunk_id: UUID
    title: str
    kind: str
    locator: str
    quote: str
    excerpt_start: int
    excerpt_end: int


class KnowledgeAnswer(BaseModel):
    message: str
    mode: Literal["extractive", "ollama", "no_evidence"]
    citations: list[Citation]


class SourceOption(BaseModel):
    kind: InternalKind
    id: UUID
    title: str
    workspace_shareable: bool = False
