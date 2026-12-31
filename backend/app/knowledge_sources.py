import re
import unicodedata
from dataclasses import dataclass
from io import BytesIO
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from docx import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from lxml.etree import XMLSyntaxError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.knowledge_index import KnowledgeError
from app.knowledge_models import KnowledgeDocument
from app.knowledge_schemas import SourceOption
from app.meeting_models import Meeting, MeetingSource
from app.models import Conversation, ConversationMessage
from app.productivity_models import MockMail

MAX_UPLOAD = 8 * 1024 * 1024
MAX_CHARS = 350_000
MAX_CHUNKS = 800
FILE_FORMATS = {
    "pdf": "application/pdf",
    "text": "text/plain",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
splitter = RecursiveCharacterTextSplitter(chunk_size=720, chunk_overlap=110)


@dataclass(frozen=True)
class Part:
    locator: str
    text: str


@dataclass(frozen=True)
class Origin:
    title: str
    shareable: bool
    parts: list[Part]


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    text = "".join(
        ch for ch in text if unicodedata.category(ch) not in {"Cc", "Cf"} or ch in "\t\n"
    )
    return "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()


def chunks(parts: list[Part]) -> list[Part]:
    combined = [(part.locator, normalize(part.text)) for part in parts]
    if sum(len(raw) for _, raw in combined) > MAX_CHARS:
        raise KnowledgeError("The extracted text exceeds 350,000 characters.")
    result = [
        Part(locator, chunk)
        for locator, raw in combined
        for chunk in splitter.split_text(raw)
        if re.search(r"\w", chunk)
    ]
    if not result:
        raise KnowledgeError("No readable text was extracted. Scanned PDFs require a text layer.")
    if len(result) > MAX_CHUNKS:
        raise KnowledgeError(
            "The document has too many searchable sections. Split it into smaller files."
        )
    return result


def parse_pdf(data: bytes) -> list[Part]:
    if not data.startswith(b"%PDF-"):
        raise KnowledgeError("The file is not a PDF.")
    pdf = PdfReader(BytesIO(data))
    if pdf.is_encrypted:
        raise KnowledgeError("Unlock the PDF before uploading.")
    if len(pdf.pages) > 100:
        raise KnowledgeError("PDFs must have 100 pages or fewer.")
    parts, count = [], 0
    for page, item in enumerate(pdf.pages, 1):
        text = item.extract_text() or ""
        count += len(text)
        if count > MAX_CHARS:
            raise KnowledgeError("The extracted text exceeds 350,000 characters.")
        parts.append(Part(f"Page {page}", text))
    return parts


def parse_docx(data: bytes) -> list[Part]:
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if (
            len(entries) > 1000
            or sum(entry.file_size for entry in entries) > 32 * 1024 * 1024
            or "word/document.xml" not in archive.namelist()
        ):
            raise KnowledgeError(
                "The file is not a supported DOCX or expands beyond the size limit."
            )
    doc = Document(BytesIO(data))
    result = [
        Part(f"Paragraph {number}", paragraph.text)
        for number, paragraph in enumerate(doc.paragraphs, 1)
        if paragraph.text.strip()
    ]
    for number, table in enumerate(doc.tables, 1):
        rows = [" | ".join(cell.text for cell in row.cells) for row in table.rows]
        result.append(Part(f"Table {number}", "\n".join(rows)))
    return result


def parse_upload(kind: str, data: bytes) -> list[Part]:
    try:
        if kind == "pdf":
            return parse_pdf(data)
        if kind == "docx":
            return parse_docx(data)
        raw = data.decode("utf-8-sig")
        if "\x00" in raw:
            raise KnowledgeError("Upload a UTF-8 text document.")
        # Preserve line range provenance even when a range splits into smaller chunks.
        lines = raw.splitlines()
        return [
            Part(
                f"Lines {start + 1}–{min(len(lines), start + 12)}",
                "\n".join(lines[start : start + 12]),
            )
            for start in range(0, len(lines), 12)
        ]
    except (
        PyPdfError,
        BadZipFile,
        XMLSyntaxError,
        UnicodeError,
        KeyError,
        ValueError,
        OSError,
    ) as exc:
        raise KnowledgeError(
            "This document could not be parsed. Check its format and encoding."
        ) from exc


def origin_access(workspace: UUID, reader: UUID):
    doc = KnowledgeDocument
    email = exists().where(
        MockMail.id == doc.origin_id,
        MockMail.workspace_id == workspace,
        MockMail.owner_id == reader,
    )
    chat = exists().where(
        Conversation.id == doc.origin_id,
        Conversation.workspace_id == workspace,
        Conversation.owner_id == reader,
    )
    meeting = exists().where(
        MeetingSource.id == doc.origin_id,
        MeetingSource.meeting_id == Meeting.id,
        MeetingSource.state == "ready",
        Meeting.workspace_id == workspace,
        or_(Meeting.owner_id == reader, Meeting.visibility == "workspace"),
    )
    return or_(
        and_(doc.kind.in_(FILE_FORMATS), doc.origin_id.is_(None)),
        and_(doc.kind == "email", email),
        and_(doc.kind == "conversation", chat),
        and_(doc.kind.in_(("meeting_transcript", "meeting_summary")), meeting),
    )


def visible(workspace: UUID, reader: UUID):
    return (
        KnowledgeDocument.workspace_id == workspace,
        or_(KnowledgeDocument.owner_id == reader, KnowledgeDocument.visibility == "workspace"),
        origin_access(workspace, reader),
    )


def internal_source(db: Session, kind: str, key: UUID, workspace: UUID, reader: UUID) -> Origin:
    if kind == "email":
        row = db.scalar(
            select(MockMail).where(
                MockMail.id == key,
                MockMail.workspace_id == workspace,
                MockMail.owner_id == reader,
            )
        )
        if row:
            return Origin(row.subject, False, [Part("Email body", row.body)])
    elif kind == "conversation":
        row = db.scalar(
            select(Conversation).where(
                Conversation.id == key,
                Conversation.workspace_id == workspace,
                Conversation.owner_id == reader,
            )
        )
        if row:
            messages = list(
                db.scalars(
                    select(ConversationMessage)
                    .where(
                        ConversationMessage.conversation_id == row.id,
                        ConversationMessage.kind.in_(("user", "answer")),
                    )
                    .order_by(ConversationMessage.ordinal.desc())
                    .limit(100)
                )
            )
            return Origin(
                row.title,
                False,
                [
                    Part(f"Message {message.ordinal}", message.content)
                    for message in reversed(messages)
                    if not message.knowledge_refs
                ],
            )
    else:
        found = db.execute(
            select(Meeting, MeetingSource)
            .join_from(MeetingSource, Meeting)
            .where(
                MeetingSource.id == key,
                MeetingSource.state == "ready",
                Meeting.workspace_id == workspace,
                or_(Meeting.owner_id == reader, Meeting.visibility == "workspace"),
            )
        ).one_or_none()
        if found:
            meeting, source = found
            items = source.lines or []
            selected = range(1, len(items) + 1)
            label = "Meeting transcript"
            if kind == "meeting_summary":
                label = "Meeting summary"
                summary = source.summary or {}
                selected = sorted({n for group in summary.values() for n in group})
            parts = []
            for number in selected:
                item = items[number - 1]
                start = item.get("start_seconds")
                suffix = f" · {start:.1f}s" if start is not None else ""
                parts.append(Part(f"Line {number}{suffix}", item["text"]))
            shareable = meeting.owner_id == reader and meeting.visibility == "workspace"
            return Origin(f"{meeting.title} · {label}"[:180], shareable, parts)
    raise KnowledgeError("Source unavailable.", 404)


def options(db: Session, workspace: UUID, reader: UUID) -> list[SourceOption]:
    mail = db.scalars(
        select(MockMail)
        .where(
            MockMail.workspace_id == workspace,
            MockMail.owner_id == reader,
        )
        .order_by(MockMail.created_at.desc())
        .limit(50)
    )
    chats = db.scalars(
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace,
            Conversation.owner_id == reader,
        )
        .order_by(Conversation.updated_at.desc())
        .limit(50)
    )
    meeting_rows = db.execute(
        select(Meeting, MeetingSource)
        .join_from(MeetingSource, Meeting)
        .where(
            MeetingSource.state == "ready",
            Meeting.workspace_id == workspace,
            or_(Meeting.owner_id == reader, Meeting.visibility == "workspace"),
        )
        .order_by(Meeting.held_at.desc(), MeetingSource.created_at.desc())
        .limit(50)
    )
    return (
        [SourceOption(kind="email", id=item.id, title=item.subject) for item in mail]
        + [SourceOption(kind="conversation", id=item.id, title=item.title) for item in chats]
        + [
            SourceOption(
                kind=kind,
                id=source.id,
                title=f"{meeting.title} · {source.kind} · {source.created_at:%Y-%m-%d %H:%M}",
                workspace_shareable=meeting.owner_id == reader
                and meeting.visibility == "workspace",
            )
            for meeting, source in meeting_rows
            for kind in ("meeting_transcript", "meeting_summary")
        ]
    )
