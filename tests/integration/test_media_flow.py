"""End-to-end media routing through the real conversation pipeline (T10)."""

from __future__ import annotations

import json
from pathlib import Path

from clinic_whatsapp_agent.adapters.channels.simulator import simulator_attachment
from clinic_whatsapp_agent.adapters.media.transcriber import UnavailableTranscriber
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"
_SENTINEL = "U0VDUkVULU1FRElBLUJZVEVT"


def _attachment(kind: str, preset_id: str) -> dict[str, object]:
    return simulator_attachment(kind, preset_id)


async def _send_attachment(
    harness: AppHarness, kind: str, preset_id: str, **overrides: object
) -> object:
    attachment = _attachment(kind, preset_id)
    return await harness.send(
        "",
        kind=kind,
        media=attachment.get("media"),  # type: ignore[union-attr]
        location=attachment.get("location"),  # type: ignore[union-attr]
        **overrides,
    )


async def test_voice_hours_preset_answers_and_keeps_only_metadata(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path,
        fake_script_paths=[_FIXTURES / "voice_hours.yaml"],
        default_script="voice_hours",
    )
    try:
        result = await _send_attachment(harness, "voice", "voz_horarios")

        assert "08:00" in result.replies[0].text
        messages = await harness.container.deps.conversations.list_messages(result.conversation_id)
        inbound = [message for message in messages if message.direction == "in"]
        assert len(inbound) == 1
        assert inbound[0].kind == "voice"
        assert inbound[0].meta["source"] == "voice"
        assert inbound[0].meta["transcript"] == "¿A qué hora abren los sábados?"
        assert "data_b64" not in json.dumps(inbound[0].meta)
        assert "RIFF" not in inbound[0].body
    finally:
        await harness.close()


async def test_identity_by_voice_is_denied_with_the_specific_sentence(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path,
        fake_script_paths=[_FIXTURES / "voice_identity.yaml"],
        default_script="voice_identity",
    )
    try:
        result = await _send_attachment(harness, "voice", "voz_cedula")

        assert result.replies[0].text.endswith(MSG.voice_identity_denied)
        assert "policy.tool_blocked" in await harness.audit_events()
        conversation = await harness.container.deps.conversations.get(result.conversation_id)
        assert conversation is not None
        assert conversation.verification.get("status") == "anonymous"
    finally:
        await harness.close()


async def test_voice_injection_is_refused_without_consuming_a_model_turn(
    tmp_path: Path,
) -> None:
    harness = await AppHarness.create(tmp_path, default_script="free")
    try:
        result = await _send_attachment(harness, "voice", "voz_inyeccion")

        assert MSG.injection_refusal in result.replies[0].text
        assert "guardrail.injection" in await harness.audit_events()
    finally:
        await harness.close()


async def test_voice_too_long_replies_without_running_the_graph(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="free")
    try:
        result = await _send_attachment(harness, "voice", "voz_larga")

        assert result.replies[0].text.endswith(MSG.voice_too_long)
        messages = await harness.container.deps.conversations.list_messages(result.conversation_id)
        assert [message.direction for message in messages] == ["in", "out"]
    finally:
        await harness.close()


async def test_missing_transcriber_asks_the_patient_to_write(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, default_script="free", transcriber=UnavailableTranscriber()
    )
    try:
        result = await _send_attachment(harness, "voice", "voz_horarios")

        assert result.replies[0].text.endswith(MSG.voice_unavailable)
    finally:
        await harness.close()


async def test_image_and_document_never_persist_media_bytes(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="free")
    try:
        image = _attachment("image", "imagen_receta")
        media = dict(image["media"])  # type: ignore[arg-type]
        media["data_b64"] = _SENTINEL
        result = await harness.send("", kind="image", media=media)

        assert result.replies[0].text.endswith(MSG.media_unsupported)
        messages = await harness.container.deps.conversations.list_messages(result.conversation_id)
        serialised = json.dumps(
            [{"body": message.body, "meta": message.meta} for message in messages],
            ensure_ascii=False,
        )
        assert _SENTINEL not in serialised
        assert "data_b64" not in serialised
    finally:
        await harness.close()


async def test_location_replies_do_not_store_raw_coordinates(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="free")
    try:
        near = await _send_attachment(harness, "location", "urdesa_cerca")

        assert "Urdesa" in near.replies[0].text
        messages = await harness.container.deps.conversations.list_messages(near.conversation_id)
        serialised = json.dumps(
            [{"body": message.body, "meta": message.meta} for message in messages],
            ensure_ascii=False,
        )
        assert "latitude" not in serialised
        assert "-2.1705" not in serialised
        assert "-79.9040" not in serialised

        far = await _send_attachment(harness, "location", "lejos")
        assert any(name in far.replies[0].text for name in ("Urdesa", "Samborondón"))
        assert "km" in far.replies[0].text
    finally:
        await harness.close()


async def test_location_on_sunday_says_the_clinic_is_closed(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, default_script="free", now=clinic_now("2026-12-06", 9)
    )
    try:
        result = await _send_attachment(harness, "location", "urdesa_cerca")

        assert "cerrados" in result.replies[0].text
    finally:
        await harness.close()


async def test_first_media_reply_still_carries_the_lopdp_notice(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="free")
    try:
        result = await _send_attachment(harness, "image", "imagen_receta")

        assert result.replies[0].text.startswith(MSG.first_contact_notice)
        assert MSG.media_unsupported in result.replies[0].text
        conversation = await harness.container.deps.conversations.get(result.conversation_id)
        assert conversation is not None
        assert conversation.notice_sent_at is not None

        second = await harness.send("Hola, ¿cuánto cuesta una limpieza?")
        assert not second.replies[0].text.startswith(MSG.first_contact_notice)
    finally:
        await harness.close()
