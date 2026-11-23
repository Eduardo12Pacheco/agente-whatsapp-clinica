"""Optional real faster-whisper check (marker ``voice``, never in default CI).

Transcribing a generated tone proves decoding, VAD and inference. Spanish
accuracy is explicitly not measured (D27/T10).
"""

from __future__ import annotations

import io
import math
import os
import struct
import wave
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.media.faster_whisper_transcriber import (
    FasterWhisperTranscriber,
)
from clinic_whatsapp_agent.config import Settings

pytestmark = pytest.mark.voice


def _tone(seconds: float = 1.0, rate: int = 16000) -> bytes:
    frames = bytearray()
    for index in range(int(seconds * rate)):
        value = int(10000 * math.sin(2 * math.pi * 440 * index / rate))
        frames += struct.pack("<h", value)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))
    return buffer.getvalue()


def test_faster_whisper_tiny_transcribes_a_generated_tone(tmp_path: Path) -> None:
    pytest.importorskip("faster_whisper")
    home = Path(os.environ.get("CLINIC_HOME", Settings().home))
    model_dir = home / "models" / "whisper-tiny"
    if not (model_dir / "model.bin").is_file():
        pytest.skip("whisper model not downloaded; run `clinic-wa voice fetch-model --size tiny`")

    transcriber = FasterWhisperTranscriber(model_dir=model_dir)
    assert transcriber.available is True

    transcript = __import__("asyncio").run(transcriber.transcribe(_tone(), "audio/wav"))

    assert transcript.language == "es"
    assert transcript.duration_s > 0
