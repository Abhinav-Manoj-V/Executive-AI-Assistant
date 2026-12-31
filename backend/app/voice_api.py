from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.assistant_api import owned_conversation, visible_message
from app.audit import audit
from app.identity_api import Db, resolve_identity, same_origin
from app.models import ConversationMessage
from app.whisper import FORMATS, MAX_AUDIO_BYTES, Transcription, VoiceError

router = APIRouter(prefix="/api/v1/voice")


def require_voice_session(request: Request, db: Db) -> None:
    resolve_identity(request, db, lock=False)
    db.close()


@router.post(
    "/transcriptions",
    response_model=Transcription,
    dependencies=[Depends(same_origin), Depends(require_voice_session)],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                kind: {"schema": {"type": "string", "format": "binary"}}
                for kind in FORMATS
                if kind != "audio/mpeg"
            },
        },
    },
)
async def transcribe(request: Request, db: Db) -> Transcription:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in FORMATS or content_type == "audio/mpeg":
        raise HTTPException(415, "Use a WebM, Ogg, MP4, or WAV audio recording.")
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > MAX_AUDIO_BYTES):
        raise HTTPException(413, "The audio upload exceeds the 8 MiB limit.")

    audio = bytearray()
    try:
        async for chunk in request.stream():
            if len(audio) + len(chunk) > MAX_AUDIO_BYTES:
                raise HTTPException(413, "The audio upload exceeds the 8 MiB limit.")
            audio.extend(chunk)
    except ClientDisconnect as exc:
        raise HTTPException(400, "The audio upload was interrupted.") from exc
    if not audio:
        raise HTTPException(422, "The recording is empty.")

    try:
        result = await run_in_threadpool(
            request.app.state.transcriber.transcribe, bytes(audio), content_type
        )
    except VoiceError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    await run_in_threadpool(record_transcription, request, db)
    return result


def record_transcription(request: Request, db):
    identity = resolve_identity(request, db, lock=False)
    audit(
        db,
        identity.workspace.id,
        identity.user.id,
        "voice_transcribed",
        actor_type="assistant",
        category="assistant",
        status="completed",
        application="assistant",
        mode="local",
    )
    db.commit()


@router.post(
    "/replies/{conversation_id}/{message_id}",
    response_class=Response,
    dependencies=[Depends(same_origin)],
    responses={200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}}},
)
def speak_reply(conversation_id: UUID, message_id: UUID, request: Request, db: Db) -> Response:
    identity = resolve_identity(request, db, lock=False)
    conversation = owned_conversation(db, identity, conversation_id)
    reply = db.scalar(
        select(ConversationMessage).where(
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.id == message_id,
            ConversationMessage.kind.in_(("answer", "clarification", "proposal")),
        )
    )
    if reply is None:
        raise HTTPException(404, "Reply unavailable.")
    content = visible_message(db, conversation, reply).content
    db.close()
    try:
        audio = request.app.state.local_speech.speak(content)
    except VoiceError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return Response(content=audio, media_type="audio/wav")
