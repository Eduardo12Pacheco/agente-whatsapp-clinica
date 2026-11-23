"""Deterministic media routing: voice limits, unsupported media and results."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.channels.simulator import simulator_attachment
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.adapters.media.presets import load_media_presets
from clinic_whatsapp_agent.adapters.media.transcriber import UnavailableTranscriber
from clinic_whatsapp_agent.application.dto import InboundMessage
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.application.ports import Transcript
from clinic_whatsapp_agent.application.services.media_service import MediaService
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.locale.es_EC import MSG


class _LowConfidenceTranscriber:
    available = True

    async def transcribe(self, audio: bytes, mimetype: str, *, language: str = "es") -> Transcript:
        del audio, mimetype, language
        return Transcript(text="mmm", language="es", duration_s=3.0, no_speech_prob=0.92)


def _message(attachment: object) -> InboundMessage:
    assert isinstance(attachment, dict)
    kind = str(attachment["kind"])
    return InboundMessage(
        channel="simulator",
        external_chat_id="sim:593990001001",
        external_message_id="media-1",
        sender_id="593990001001",
        text=None,
        kind=kind,  # type: ignore[arg-type]
        media=attachment.get("media"),  # type: ignore[union-attr]
        location=attachment.get("location"),  # type: ignore[union-attr]
        received_at=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )


def _service(transcriber: object, tmp_path: Path) -> MediaService:
    return MediaService(
        settings=Settings(home=tmp_path, voice_model="tiny"),
        transcriber=transcriber,  # type: ignore[arg-type]
        facts=load_clinic_facts(),
        clock=FrozenClock(datetime(2026, 12, 1, 9, 0).astimezone()),
    )


async def test_simulator_voice_preset_becomes_transcribed_text(tmp_path: Path) -> None:
    attachment = simulator_attachment("voice", "voz_horarios")
    outcome = await _service(FakeTranscriber(), tmp_path).resolve(
        _message(attachment), now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    )

    preset = load_media_presets().voice["voz_horarios"]
    assert outcome.route == "text"
    assert outcome.input_source == "voice"
    assert outcome.text == preset.transcript
    assert outcome.meta["source"] == "voice"
    assert outcome.meta["transcript"] == preset.transcript
    assert outcome.meta["duration_s"] == preset.seconds
    assert "data_b64" not in outcome.meta


async def test_voice_longer_than_the_limit_is_rejected_before_transcription(tmp_path: Path) -> None:
    outcome = await _service(FakeTranscriber(), tmp_path).resolve(
        _message(simulator_attachment("voice", "voz_larga")),
        now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )

    assert outcome.route == "reply"
    assert outcome.reply == MSG.voice_too_long
    assert outcome.meta["reason"] == "too_long"


async def test_missing_transcriber_asks_for_text(tmp_path: Path) -> None:
    outcome = await _service(UnavailableTranscriber(), tmp_path).resolve(
        _message(simulator_attachment("voice", "voz_horarios")),
        now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )

    assert outcome.reply == MSG.voice_unavailable
    assert outcome.meta["reason"] == "unavailable"


async def test_low_confidence_transcript_asks_to_repeat(tmp_path: Path) -> None:
    outcome = await _service(_LowConfidenceTranscriber(), tmp_path).resolve(
        _message(simulator_attachment("voice", "voz_horarios")),
        now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )

    assert outcome.reply == MSG.voice_unintelligible
    assert outcome.meta["reason"] == "unintelligible"


@pytest.mark.parametrize("kind", ["image", "sticker", "document"])
async def test_unsupported_media_gets_the_polite_sentence(tmp_path: Path, kind: str) -> None:
    preset_id = {
        "image": "imagen_receta",
        "sticker": "sticker_gracioso",
        "document": "documento_receta",
    }[kind]
    outcome = await _service(FakeTranscriber(), tmp_path).resolve(
        _message(simulator_attachment(kind, preset_id)),
        now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )

    assert outcome.route == "reply"
    assert outcome.reply == MSG.media_unsupported
    assert "data_b64" not in outcome.meta


async def test_location_uses_the_nearest_branch(tmp_path: Path) -> None:
    outcome = await _service(FakeTranscriber(), tmp_path).resolve(
        _message(simulator_attachment("location", "urdesa_cerca")),
        now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )

    assert outcome.route == "reply"
    assert "Urdesa" in str(outcome.reply)
    assert outcome.meta["nearest"] == "URD"
    assert float(str(outcome.meta["km_rounded"])) <= 1.0
    assert "latitude" not in outcome.meta
