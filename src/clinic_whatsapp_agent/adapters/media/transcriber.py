"""Transcriber adapter used when the voice extra or the model is absent (D27)."""

from __future__ import annotations

from clinic_whatsapp_agent.application.ports import Transcript

__all__ = ["UnavailableTranscriber"]


class UnavailableTranscriber:
    """Always reports ``available=False`` and never transcribes."""

    def __init__(self, reason: str = "faster-whisper not installed") -> None:
        self.reason = reason

    @property
    def available(self) -> bool:
        """Whether voice transcription can run in this process."""
        return False

    async def transcribe(self, audio: bytes, mimetype: str, *, language: str = "es") -> Transcript:
        """Return an empty transcript; the media service asks for text instead."""
        del audio, mimetype
        return Transcript(text="", language=language)
