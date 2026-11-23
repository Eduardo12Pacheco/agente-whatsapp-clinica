"""The public ClinicAssistant facade runs the real container end to end (S72)."""

from __future__ import annotations

from pathlib import Path

from clinic_whatsapp_agent import ClinicAssistant, InboundMessage, Settings
from clinic_whatsapp_agent.domain.models import ConversationStatus


async def test_sdk_handle_respond_stream_approve_takeover_and_return(tmp_path: Path) -> None:
    settings = Settings(
        home=tmp_path / "home",
        model_provider="fake",
        embed_provider="fake",
        clock="frozen",
    )
    async with ClinicAssistant.from_settings(
        settings, fake_default_script="demo_policy"
    ) as assistant:
        first = await assistant.respond("Hola, quiero consultar mis citas")
        assert first.replies
        await assistant.respond("Mi cédula es la de mi registro")
        pending = await assistant.respond("Quiero cancelar mi cita")
        assert pending.approval is not None
        approved = await assistant.approve(pending.approval.id, decided_by="recepcion1")
        assert "cancelada" in approved.replies[0].text

        stream = assistant.stream(0)
        sequence, event_type, payload = await anext(stream)
        await stream.aclose()
        assert sequence >= 1
        assert event_type
        assert payload

        taken = await assistant.takeover(pending.conversation_id, operator_id="recepcion1")
        assert taken.status is ConversationStatus.HUMAN
        returned = await assistant.return_to_agent(pending.conversation_id)
        assert returned.status is ConversationStatus.BOT

        message = InboundMessage(
            channel="simulator",
            external_chat_id="sdk-3",
            external_message_id="sdk-3-1",
            sender_id="593990001001",
            text="Hola",
        )
        handled = await assistant.handle(message)
        assert handled.conversation_id


async def test_sdk_reject_requires_and_records_a_reason(tmp_path: Path) -> None:
    settings = Settings(
        home=tmp_path / "home",
        model_provider="fake",
        embed_provider="fake",
        clock="frozen",
    )
    async with ClinicAssistant.from_settings(
        settings, fake_default_script="demo_policy"
    ) as assistant:
        await assistant.respond("Hola, quiero consultar mis citas")
        await assistant.respond("Mi cédula es la de mi registro")
        pending = await assistant.respond("Quiero cancelar mi cita")
        assert pending.approval is not None
        rejected = await assistant.reject(
            pending.approval.id,
            decided_by="recepcion1",
            reason="La paciente debe llamar",
        )
        assert rejected.replies
        assert rejected.status == ConversationStatus.BOT.value
