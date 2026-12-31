import io
import os
import struct
import wave
from math import pi, sin
from pathlib import Path
from uuid import uuid4

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Conversation
from app.provision import provision_member
from app.settings import Settings
from app.whisper import MAX_AUDIO_BYTES, LocalWhisper, Transcription, VoiceError, decode_audio


def wave_bytes(seconds: int, amplitude: int = 8000) -> bytes:
    sink = io.BytesIO()
    with wave.open(sink, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(
            b"".join(
                struct.pack("<h", round(amplitude * sin(2 * pi * 220 * index / 8000)))
                for index in range(8000 * seconds)
            )
        )
    return sink.getvalue()


@pytest.mark.parametrize(
    "container,codec,kind",
    [
        ("webm", "libopus", "audio/webm"),
        ("ogg", "libopus", "audio/ogg"),
        ("mp4", "aac", "audio/mp4"),
    ],
)
def test_decode_browser_containers(container, codec, kind):
    stream = io.BytesIO()
    samples = (np.sin(2 * np.pi * 220 * np.arange(48000) / 48000) * 8000).astype(np.int16)
    with av.open(stream, mode="w", format=container) as encoded:
        audio = encoded.add_stream(codec, rate=48000)
        audio.layout = "mono"
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = 48000
        for packet in audio.encode(frame):
            encoded.mux(packet)
        for packet in audio.encode():
            encoded.mux(packet)
    decoded = decode_audio(stream.getvalue(), kind)
    assert decoded.dtype == np.float32
    assert 15000 < len(decoded) < 17000


@pytest.mark.parametrize(
    "audio,kind,code",
    [
        (b"not audio", "audio/webm", 422),
        (wave_bytes(1), "audio/mp4", 422),
        (wave_bytes(1, amplitude=0), "audio/wav", 422),
        (wave_bytes(31), "audio/wav", 413),
    ],
    ids=["invalid", "mismatched", "silent", "overlong"],
)
def test_reject_invalid_silent_or_overlong_audio(audio, kind, code):
    with pytest.raises(VoiceError) as error:
        decode_audio(audio, kind)
    assert error.value.status == code


def test_missing_model_keeps_voice_unavailable(tmp_path):
    with pytest.raises(VoiceError, match="Set up the local Whisper model") as error:
        LocalWhisper(tmp_path).transcribe(wave_bytes(1), "audio/wav")
    assert error.value.status == 503


@pytest.mark.skipif(
    not os.environ.get("PHASE5_AUDIO_FIXTURE"),
    reason="Set PHASE5_AUDIO_FIXTURE to a generated synthetic speech recording.",
)
def test_real_whisper_transcribes_synthetic_command(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    path = Path(os.environ["PHASE5_AUDIO_FIXTURE"])
    result = LocalWhisper(Settings().whisper_model_dir).transcribe(path.read_bytes(), "audio/wav")
    assert "workspace summary" in result.text.casefold()
    assert result.language == "en" and 1 < result.duration_seconds < 10


@pytest.mark.skipif(
    os.environ.get("RUN_IDENTITY_TESTS") != "1",
    reason="Run the localhost verifier for authenticated voice routes.",
)
def test_voice_api_requires_auth_checks_origin_and_keeps_text_out_of_chat():
    settings = Settings()
    assert settings.database_url and settings.database_url.path.startswith("/phase2_test_")
    engine = create_engine(str(settings.database_url))
    tag = uuid4().hex[:12]
    email = f"voice-{tag}@example.test"
    password = "voice-check-fixture-only"
    payload = wave_bytes(1)
    endpoint = "/api/v1/voice/transcriptions"

    class Stub:
        def transcribe(self, data, kind):
            assert data == payload and kind == "audio/wav"
            return Transcription(text="Show workspace summary.", language="en", duration_seconds=1)

    try:
        with Session(engine) as db:
            workspace = provision_member(
                db,
                email=email,
                full_name="Voice Fixture",
                slug=f"voice-{tag}",
                workspace_name="Voice Fixture",
                role="executive",
                password=password,
            )
            db.commit()
        app = create_app(settings)
        with TestClient(app) as client:
            app.state.transcriber = Stub()
            headers = {"Origin": settings.frontend_origin, "Content-Type": "audio/wav"}
            assert client.post(endpoint, content=payload, headers=headers).status_code == 401
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": password},
                    headers=headers | {"Content-Type": "application/json"},
                ).status_code
                == 204
            )
            assert (
                client.post(
                    endpoint, content=payload, headers=headers | {"Origin": "http://localhost:1234"}
                ).status_code
                == 403
            )
            assert (
                client.post(
                    endpoint, content=payload, headers=headers | {"Content-Type": "text/plain"}
                ).status_code
                == 415
            )
            assert (
                client.post(
                    endpoint,
                    content=payload,
                    headers=headers
                    | {
                        "Content-Length": str(MAX_AUDIO_BYTES + 1),
                    },
                ).status_code
                == 413
            )
            assert client.post(endpoint, content=b"", headers=headers).status_code == 422
            result = client.post(endpoint, content=payload, headers=headers)
            assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
            assert result.json()["text"] == "Show workspace summary."
            with Session(engine) as db:
                assert (
                    db.scalar(
                        select(func.count())
                        .select_from(Conversation)
                        .where(Conversation.workspace_id == workspace)
                    )
                    == 0
                )
    finally:
        engine.dispose()
