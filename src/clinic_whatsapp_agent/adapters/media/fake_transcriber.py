"""Deterministic fake transcriber keyed by the bundled voice presets (D19/D27)."""

from __future__ import annotations

import hashlib

from clinic_whatsapp_agent.adapters.media.presets import (
    MediaPresets,
    load_media_presets,
    make_fake_voice,
)
from clinic_whatsapp_agent.application.ports import Transcript

__all__ = ["FakeTranscriber", "make_fake_voice"]


class FakeTranscriber:
    """Map ``sha256(make_fake_voice(preset_id))`` to its scripted transcript."""

    available = True

    def __init__(self, presets: MediaPresets | None = None) -> None:
        self._presets = presets or load_media_presets()
        self._by_hash: dict[str, Transcript] = {}
        for preset in self._presets.voice.values():
            audio = make_fake_voice(preset.id)
            self._by_hash[hashlib.sha256(audio).hexdigest()] = Transcript(
                text=preset.transcript,
                language="es",
                duration_s=float(preset.seconds),
                avg_logprob=-0.2,
                no_speech_prob=0.01,
            )

    async def transcribe(self, audio: bytes, mimetype: str, *, language: str = "es") -> Transcript:
        """Return the scripted transcript or an empty result for unknown bytes."""
        del mimetype
        digest = hashlib.sha256(audio).hexdigest()
        known = self._by_hash.get(digest)
        if known is None:
            return Transcript(text="", language=language)
        return known
