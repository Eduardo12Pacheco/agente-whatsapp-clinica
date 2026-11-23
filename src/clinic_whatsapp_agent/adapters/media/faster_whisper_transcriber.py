"""faster-whisper transcriber seam (D27), imported lazily and never in CI.

``faster_whisper`` is only imported by :meth:`_load_model`, so importing the
package (or this module) without the ``[voice]`` extra stays cheap and safe.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
from pathlib import Path
from typing import Any

from clinic_whatsapp_agent.adapters.media.voice_models import model_status
from clinic_whatsapp_agent.application.ports import Transcript

__all__ = ["FasterWhisperTranscriber"]


class FasterWhisperTranscriber:
    """CPU int8 faster-whisper adapter with a locally downloaded model."""

    def __init__(self, model_dir: Path, *, model_size: str = "small") -> None:
        self._model_dir = Path(model_dir)
        self._model_size = model_size
        self._model: Any | None = None

    @property
    def available(self) -> bool:
        """Whether the optional dependency and the model files are present."""
        if importlib.util.find_spec("faster_whisper") is None:
            return False
        return model_status(self._model_size, self._model_dir) == "ready"

    def _load_model(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found, import-untyped, unused-ignore]  # noqa: PLC0415

            cpu_threads = min(4, os.cpu_count() or 1)
            self._model = WhisperModel(
                str(self._model_dir),
                device="cpu",
                compute_type="int8",
                cpu_threads=cpu_threads,
            )
        return self._model

    def _transcribe_sync(self, audio: bytes, language: str) -> Transcript:
        model = self._load_model()
        segments, info = model.transcribe(
            io.BytesIO(audio),
            language=language,
            vad_filter=True,
            beam_size=5,
            condition_on_previous_text=False,
        )
        parts: list[str] = []
        logprobs: list[float] = []
        no_speech: list[float] = []
        for segment in segments:
            parts.append(str(segment.text))
            logprobs.append(float(getattr(segment, "avg_logprob", 0.0)))
            no_speech.append(float(getattr(segment, "no_speech_prob", 0.0)))
        duration = float(getattr(info, "duration", 0.0) or 0.0)
        return Transcript(
            text=" ".join(part.strip() for part in parts).strip(),
            language=str(getattr(info, "language", language) or language),
            duration_s=duration,
            avg_logprob=sum(logprobs) / len(logprobs) if logprobs else 0.0,
            no_speech_prob=max(no_speech) if no_speech else 1.0,
        )

    async def transcribe(self, audio: bytes, mimetype: str, *, language: str = "es") -> Transcript:
        """Transcribe in a worker thread so the event loop stays responsive."""
        del mimetype
        return await asyncio.to_thread(self._transcribe_sync, audio, language)
