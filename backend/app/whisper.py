from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

import av
import numpy as np
from faster_whisper import WhisperModel
from numpy.typing import NDArray
from pydantic import BaseModel

from app.download_whisper import MODEL_FILES

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_AUDIO_SECONDS = 30
SAMPLE_RATE = 16_000
FORMATS = {
    "audio/webm": "matroska",
    "audio/ogg": "ogg",
    "audio/mp4": "mov",
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
}
MAX_TRANSCRIPT_LENGTH = 2500


class VoiceError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Transcription(BaseModel):
    text: str
    language: str
    duration_seconds: float


def signature_matches(data: bytes, content_type: str) -> bool:
    return {
        "audio/webm": data.startswith(bytes.fromhex("1a45dfa3")),
        "audio/ogg": data.startswith(b"OggS"),
        "audio/mp4": data[4:8] == b"ftyp",
        "audio/wav": data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        "audio/mpeg": data.startswith(b"ID3")
        or (len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224),
    }.get(content_type, False)


def decode_audio(
    data: bytes, content_type: str, *, max_seconds: int = MAX_AUDIO_SECONDS
) -> NDArray:
    if not signature_matches(data, content_type):
        raise VoiceError(422, "The recording does not match its audio format.")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks = []
    count = 0

    def collect(frames) -> None:
        nonlocal count
        for frame in frames:
            count += frame.samples
            if count > SAMPLE_RATE * max_seconds:
                raise VoiceError(413, f"Recordings must be {max_seconds} seconds or shorter.")
            chunks.append(frame.to_ndarray().reshape(-1))

    try:
        with av.open(BytesIO(data), mode="r", format=FORMATS[content_type]) as container:
            if len(container.streams.audio) != 1 or container.streams.video:
                raise VoiceError(422, "Upload a recording with one audio track.")
            for frame in container.decode(audio=0):
                collect(resampler.resample(frame))
            collect(resampler.resample(None))
    except av.error.FFmpegError as exc:
        raise VoiceError(422, "The recording could not be decoded.") from exc
    if count < SAMPLE_RATE // 4:
        raise VoiceError(422, "Record at least a quarter of a second of speech.")
    samples = np.concatenate(chunks).astype(np.float32) / 32768.0
    if np.max(np.abs(samples)) < 0.0005:
        raise VoiceError(422, "No clear speech was detected. Try another recording.")
    return samples


class LocalWhisper:
    def __init__(self, model_dir: Path, language: str | None = None) -> None:
        self.model_dir = model_dir
        self.language = language or None
        self.model: WhisperModel | None = None
        self.slot = BoundedSemaphore(1)

    def get_model(self) -> WhisperModel:
        if self.model is None:
            if not all((self.model_dir / name).is_file() for name in MODEL_FILES):
                raise VoiceError(503, "Set up the local Whisper model before transcribing.")
            try:
                self.model = WhisperModel(
                    str(self.model_dir),
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=4,
                    num_workers=1,
                    local_files_only=True,
                )
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                raise VoiceError(503, "The local Whisper model could not be loaded.") from exc
        return self.model

    def transcribe(self, data: bytes, content_type: str) -> Transcription:
        if not self.slot.acquire(blocking=False):
            raise VoiceError(429, "The local transcriber is busy. Try again in a moment.")
        try:
            samples = decode_audio(data, content_type)
            model = self.get_model()
            try:
                segments, info = model.transcribe(
                    samples,
                    language=self.language,
                    beam_size=1,
                    temperature=0,
                    condition_on_previous_text=False,
                    vad_filter=True,
                )
                text = " ".join(" ".join(segment.text.split()) for segment in segments).strip()
            except (OSError, RuntimeError, ValueError) as exc:
                raise VoiceError(503, "Local transcription could not finish. Try again.") from exc
            if not text:
                raise VoiceError(422, "No clear speech was detected. Try another recording.")
            if len(text) > MAX_TRANSCRIPT_LENGTH:
                raise VoiceError(422, "The transcript is too long. Record a shorter message.")
            return Transcription(
                text=text,
                language=info.language,
                duration_seconds=round(len(samples) / SAMPLE_RATE, 2),
            )
        finally:
            self.slot.release()
