import sys
import wave
from io import BytesIO
from threading import BoundedSemaphore

from app.whisper import VoiceError

SAPI_PCM_16_KHZ_MONO = 18
SAPI_PLAIN_TEXT = 16
MAX_SPEECH_LENGTH = 2500


class LocalSpeech:
    """Render previously saved replies with the Windows desktop speech engine."""

    def __init__(self) -> None:
        self.slot = BoundedSemaphore(1)

    def speak(self, text: str) -> bytes:
        if not 1 <= len(text.strip()) <= MAX_SPEECH_LENGTH:
            raise VoiceError(422, "This reply is too long or empty for local playback.")
        if sys.platform != "win32":
            raise VoiceError(
                503, "Local playback requires a browser voice on this operating system."
            )
        if not self.slot.acquire(blocking=False):
            raise VoiceError(429, "The local speech engine is busy. Try again in a moment.")
        try:
            return self.render_windows(text)
        finally:
            self.slot.release()

    @staticmethod
    def render_windows(text: str) -> bytes:
        try:
            import pythoncom
            from win32com.client import Dispatch
        except (ImportError, OSError) as exc:
            raise VoiceError(503, "The Windows speech components are unavailable.") from exc

        voice = stream = audio_format = None
        initialized = False
        try:
            pythoncom.CoInitialize()
            initialized = True
            voice = Dispatch("SAPI.SpVoice")
            stream = Dispatch("SAPI.SpMemoryStream")
            audio_format = Dispatch("SAPI.SpAudioFormat")
            audio_format.Type = SAPI_PCM_16_KHZ_MONO
            stream.Format = audio_format
            voice.AudioOutputStream = stream
            voice.Speak(text, SAPI_PLAIN_TEXT)
            pcm = bytes(stream.GetData())
        except (OSError, pythoncom.com_error) as exc:
            raise VoiceError(503, "The Windows speech engine could not read this reply.") from exc
        finally:
            voice = stream = audio_format = None
            if initialized:
                pythoncom.CoUninitialize()

        if not pcm:
            raise VoiceError(503, "The local voice returned an empty recording.")
        audio = BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(pcm)
        return audio.getvalue()
