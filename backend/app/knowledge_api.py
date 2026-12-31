import asyncio
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.approvals import create_approval, validate_action
from app.assistant_schemas import approval_card
from app.capabilities import action_keys, require
from app.identity_api import CurrentIdentity, Db, Identity, audit, resolve_identity, same_origin
from app.knowledge_models import KnowledgeDocument
from app.knowledge_schemas import (
    DocumentCard,
    ImportSource,
    KnowledgeAnswer,
    Question,
    Revision,
    SourceOption,
)
from app.knowledge_service import load_chunks
from app.knowledge_sources import FILE_FORMATS, MAX_UPLOAD, internal_source, options
from app.productivity_schemas import DeleteDocument, ShareDocument

router = APIRouter(prefix="/api/v1/documents")
mutation = [Depends(same_origin)]
doc = KnowledgeDocument


def card(item: KnowledgeDocument) -> DocumentCard:
    return DocumentCard.model_validate(item)


def owner_filter(identity: Identity):
    return (doc.workspace_id == identity.workspace.id, doc.owner_id == identity.user.id)


def locked_document(db: Session, identity: Identity, key: UUID) -> KnowledgeDocument:
    item = db.scalar(select(doc).where(doc.id == key, *owner_filter(identity)).with_for_update())
    if not item or item.state == "deleting":
        raise HTTPException(404, "Document unavailable.")
    return item


def lock_import(db: Session, identity: Identity) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {
            "scope": f"knowledge-intake:{identity.workspace.id}:{identity.user.id}",
        },
    )


@router.get("")
def list_documents(db: Db, identity: CurrentIdentity) -> list[DocumentCard]:
    # The owner's management view includes failed or inaccessible imports so they can delete them.
    return [
        card(item)
        for item in db.scalars(
            select(doc)
            .where(
                *owner_filter(identity),
                doc.state != "deleting",
            )
            .order_by(doc.created_at.desc(), doc.id.desc())
            .limit(100)
        )
    ]


@router.get("/sources")
def list_sources(db: Db, identity: CurrentIdentity) -> list[SourceOption]:
    require(db, identity, ("knowledge",), "List available sources for Knowledge.")
    return options(db, identity.workspace.id, identity.user.id)


def upload_session(request: Request, db: Db):
    identity = resolve_identity(request, db, lock=False)
    require(db, identity, ("knowledge",), "Upload a document for local indexing.")
    db.close()


def save_upload(request: Request, kind: str, name: str, visibility: str, data: bytes):
    with Session(request.app.state.engine) as db:
        identity = resolve_identity(request, db, lock=True)
        require(db, identity, ("knowledge",), "Index an uploaded document.")
        if identity.workspace.owner_id is not None and visibility == "workspace":
            raise HTTPException(
                403, "Upload privately, then request approval to share this document."
            )
        lock_import(db, identity)
        checksum = sha256(data).hexdigest()
        prior = db.scalar(
            select(doc).where(
                *owner_filter(identity),
                doc.state != "deleting",
                doc.digest == checksum,
                doc.kind == kind,
                doc.visibility == visibility,
            )
        )
        if prior:
            return card(prior)
        item = doc(
            title=name,
            kind=kind,
            visibility=visibility,
            digest=checksum,
            upload=data,
            owner_id=identity.user.id,
            workspace_id=identity.workspace.id,
            revision=1,
            state="queued",
        )
        db.add(item)
        audit(db, item.workspace_id, item.owner_id, "knowledge_document_uploaded")
        db.flush()
        result = card(item)
        db.commit()
        return result


@router.post(
    "/upload", dependencies=[Depends(same_origin), Depends(upload_session)], status_code=202
)
async def upload(
    request: Request,
    kind: str,
    name: str = Query(min_length=1, max_length=180),
    visibility: str = "private",
) -> DocumentCard:
    clean = name.strip()
    if not clean or any(ord(char) < 32 or char in "/\\" for char in clean):
        raise HTTPException(422, "Use a plain document name.")
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != FILE_FORMATS.get(kind):
        raise HTTPException(415, "Choose a PDF, UTF-8 text or DOCX document.")
    if visibility not in {"private", "workspace"}:
        raise HTTPException(422, "Choose a supported visibility.")
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or int(length) > MAX_UPLOAD):
        raise HTTPException(413, "Document uploads are limited to 8 MiB.")
    body = bytearray()
    try:
        async with asyncio.timeout(25):
            async for block in request.stream():
                if len(body) + len(block) > MAX_UPLOAD:
                    raise HTTPException(413, "Document uploads are limited to 8 MiB.")
                body.extend(block)
    except TimeoutError as exc:
        raise HTTPException(408, "The document upload timed out.") from exc
    except ClientDisconnect as exc:
        raise HTTPException(400, "The document upload was interrupted.") from exc
    if not body:
        raise HTTPException(422, "Choose a nonempty document.")
    return await run_in_threadpool(save_upload, request, kind, clean, visibility, bytes(body))


@router.post("/import", dependencies=mutation, status_code=202)
def import_source(data: ImportSource, db: Db, identity: CurrentIdentity) -> DocumentCard:
    require(db, identity, ("knowledge",), "Index a permitted internal source.")
    if identity.workspace.owner_id is not None and data.visibility == "workspace":
        raise HTTPException(403, "Import privately, then request approval to share this document.")
    origin = internal_source(db, data.kind, data.source_id, identity.workspace.id, identity.user.id)
    if data.visibility == "workspace" and not origin.shareable:
        raise HTTPException(403, "This source cannot be shared through Knowledge.")
    lock_import(db, identity)
    existing = db.scalar(
        select(doc).where(
            *owner_filter(identity),
            doc.state != "deleting",
            doc.kind == data.kind,
            doc.origin_id == data.source_id,
            doc.visibility == data.visibility,
        )
    )
    if existing:
        return card(existing)
    item = doc(
        title=origin.title,
        kind=data.kind,
        origin_id=data.source_id,
        visibility=data.visibility,
        owner_id=identity.user.id,
        workspace_id=identity.workspace.id,
        revision=1,
        state="queued",
    )
    db.add(item)
    audit(db, item.workspace_id, item.owner_id, "knowledge_source_imported")
    db.flush()
    result = card(item)
    db.commit()
    return result


@router.post("/search", dependencies=mutation)
def search(data: Question, request: Request, db: Db, identity: CurrentIdentity) -> KnowledgeAnswer:
    require(db, identity, ("knowledge",), "Search and retrieve workspace Knowledge.")
    result = request.app.state.knowledge.ask(
        db, identity.workspace.id, identity.user.id, data.question
    )
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "knowledge_retrieved",
        application="knowledge",
        permission="knowledge",
        mode="local",
    )
    db.commit()
    return result


@router.get("/{key}/chunks/{chunk_id}")
def source(key: UUID, chunk_id: UUID, db: Db, identity: CurrentIdentity):
    require(db, identity, ("knowledge",), "Open the referenced Knowledge document.")
    row = load_chunks(db, identity.workspace.id, identity.user.id, [chunk_id]).get(chunk_id)
    if not row or row[1].id != key:
        raise HTTPException(404, "Source unavailable.")
    chunk, document = row
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "knowledge_source_read",
        application="knowledge",
        resource_id=key,
        permission="knowledge",
        mode="local",
    )
    db.commit()
    return {
        "id": chunk.id,
        "title": document.title,
        "kind": document.kind,
        "locator": chunk.locator,
        "content": chunk.content,
    }


@router.post("/{key}/reindex", dependencies=mutation, status_code=202)
def reindex(key: UUID, data: Revision, db: Db, identity: CurrentIdentity) -> DocumentCard:
    require(db, identity, ("knowledge",), "Re-index the document.")
    item = locked_document(db, identity, key)
    if item.revision != data.revision:
        raise HTTPException(409, "This document changed. Refresh and try again.")
    if item.state in {"queued", "indexing"}:
        return card(item)
    if item.origin_id:
        origin = internal_source(
            db, item.kind, item.origin_id, identity.workspace.id, identity.user.id
        )
        item.title = origin.title
    item.state, item.error = "queued", None
    item.revision += 1
    audit(db, item.workspace_id, item.owner_id, "knowledge_document_reindexed")
    result = card(item)
    db.commit()
    return result


@router.post("/{key}/delete", dependencies=mutation, status_code=202)
def remove(key: UUID, data: Revision, db: Db, identity: CurrentIdentity):
    action = DeleteDocument(action="delete_document", document_id=key, revision=data.revision)
    return propose_document(db, identity, action)


@router.post("/{key}/share", dependencies=mutation, status_code=202)
def share(key: UUID, data: Revision, db: Db, identity: CurrentIdentity):
    action = ShareDocument(action="share_document", document_id=key, revision=data.revision)
    return propose_document(db, identity, action)


def propose_document(db, identity, action):
    require(db, identity, action_keys(action), "Prepare the document operation for review.")
    proposal = create_approval(db, identity, validate_action(db, identity, action))
    db.commit()
    return approval_card(proposal)
