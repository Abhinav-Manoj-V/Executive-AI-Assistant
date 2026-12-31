from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.meeting_models import Base
from app.productivity_models import Owned


class KnowledgeDocument(Owned, Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint("visibility IN ('private', 'workspace')", name="ck_knowledge_visibility"),
        CheckConstraint(
            "state IN ('queued', 'indexing', 'ready', 'failed', 'deleting')",
            name="ck_knowledge_state",
        ),
        CheckConstraint(
            "kind IN ('pdf','text','docx','email','meeting_transcript',"
            "'meeting_summary','conversation')",
            name="ck_knowledge_kind",
        ),
        Index("ix_knowledge_workspace", "workspace_id", "created_at"),
        Index("ix_knowledge_work", "state", "created_at"),
    )

    title: Mapped[str] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(24))
    origin_id: Mapped[UUID | None] = mapped_column(Uuid)
    visibility: Mapped[str] = mapped_column(String(16))
    digest: Mapped[str | None] = mapped_column(String(64))
    upload: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(12))
    error: Mapped[str | None] = mapped_column(String(250))


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "revision", "position", name="uq_knowledge_chunk_position"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE")
    )
    revision: Mapped[int]
    position: Mapped[int]
    locator: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
