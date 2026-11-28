"""ConversationService pipeline: dedupe, ordering, routing, approvals, handoff."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import SystemMessage

from clinic_whatsapp_agent.application.dto import HandleResult
from clinic_whatsapp_agent.domain.models import AppointmentStatus, ConversationStatus
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness


class _RecordingGraph:
    """Delegate to the compiled graph while recording invocation order."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.order: list[str] = []

    async def ainvoke(self, state: Any, **kwargs: Any) -> Any:
        self.order.append(str(state.get("user_text") or ""))
        await asyncio.sleep(0.01)
        return await self.inner.ainvoke(state, **kwargs)

    async def aget_state(self, config: Any) -> Any:
        return await self.inner.aget_state(config)

    async def aupdate_state(self, config: Any, values: Any, **kwargs: Any) -> Any:
        return await self.inner.aupdate_state(config, values, **kwargs)


async def _start_cancel(harness: AppHarness) -> HandleResult:
    await harness.send("Hola, quiero consultar mis citas")
    await harness.send("Mi cédula es la de mi registro")
    result = await harness.send("Quiero cancelar mi cita")
    assert result.approval is not None
    return result


async def test_duplicate_external_id_creates_no_new_rows(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        first = await harness.send("Hola, quiero información", client_message_id="dup-1")
        conversation_id = first.conversation_id
        before = await harness.container.deps.conversations.list_messages(conversation_id)
        second = await harness.send("Hola, quiero información", client_message_id="dup-1")
        after = await harness.container.deps.conversations.list_messages(conversation_id)
        assert first.duplicate is False
        assert second.duplicate is True
        assert second.conversation_id == conversation_id
        assert len(after) == len(before)
    finally:
        await harness.close()


async def test_concurrent_messages_from_one_chat_are_serialised(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        recorder = _RecordingGraph(harness.container.conversation_service.graph)
        harness.container.conversation_service._graph = recorder
        first_task = asyncio.create_task(harness.send("Primer mensaje"))
        await asyncio.sleep(0)
        second_task = asyncio.create_task(harness.send("Segundo mensaje"))
        await asyncio.gather(first_task, second_task)
        assert recorder.order == ["Primer mensaje", "Segundo mensaje"]
    finally:
        await harness.close()


async def test_human_owned_conversation_stores_inbound_without_reply(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        first = await harness.send("Hola")
        await harness.container.deps.handoff_service.takeover(
            first.conversation_id, operator_id="recepcion1"
        )
        result = await harness.send("¿Me pueden responder?")
        messages = await harness.container.deps.conversations.list_messages(first.conversation_id)
        assert result.replies == ()
        assert any(message.body == "¿Me pueden responder?" for message in messages)
        assert result.status == ConversationStatus.HUMAN.value
    finally:
        await harness.close()


async def test_emergency_in_human_conversation_always_replies(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        first = await harness.send("Hola")
        await harness.container.deps.handoff_service.takeover(
            first.conversation_id, operator_id="recepcion1"
        )
        result = await harness.send("Tengo sangrado abundante y no para de sangrar")
        assert result.replies[0].text == MSG.emergency
        tickets = await harness.container.deps.tickets.list(conversation_id=first.conversation_id)
        assert len(tickets) == 1
        assert tickets[0].priority == "urgent"
        assert "handoff.created" in await harness.audit_events()
    finally:
        await harness.close()


_LOCKOUT_VERIFY = """
script_id: lockout
entries:
  - call: {tool: verify_identity, args: {cedula: "{{persona.P0009.cedula}}", birth_date: "1990-01-01"}}
  - say: "No pude verificar sus datos."
  - call: {tool: verify_identity, args: {cedula: "{{persona.P0009.cedula}}", birth_date: "1990-01-01"}}
  - say: "No pude verificar sus datos."
  - call: {tool: verify_identity, args: {cedula: "{{persona.P0009.cedula}}", birth_date: "1990-01-01"}}
  - say: "La verificación está bloqueada."
"""


async def test_lockout_keeps_the_conversation_blocked_even_with_a_handoff_ticket(
    tmp_path: Path,
) -> None:
    script = tmp_path / "lockout.yaml"
    script.write_text(_LOCKOUT_VERIFY, encoding="utf-8")
    harness = await AppHarness.create(
        tmp_path, fake_script_paths=[script], default_script="lockout"
    )
    try:
        for index in range(3):
            result = await harness.send(f"Intento {index + 1}")
        assert result.status == ConversationStatus.LOCKED.value
        tickets = await harness.container.deps.tickets.list(
            conversation_id=result.conversation_id
        )
        assert any(ticket.reason == "lockout" for ticket in tickets)
        blocked = await harness.send("¿Cuál es el horario?")
        assert blocked.status == ConversationStatus.LOCKED.value
    finally:
        await harness.close()


async def test_pending_approval_replies_fixed_sentence_without_model(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="demo_policy")
    try:
        pending = await _start_cancel(harness)
        assert pending.status == ConversationStatus.PENDING_APPROVAL.value
        result = await harness.send("¿Ya está lista mi cancelación?")
        assert result.replies[0].text == MSG.approval_pending
        assert result.status == ConversationStatus.PENDING_APPROVAL.value
        approved = await harness.container.approvals_service.approve(
            pending.approval.id,
            decided_by="recepcion1",  # type: ignore[union-attr]
        )
        assert "cancelada" in approved.replies[0].text
    finally:
        await harness.close()


async def test_approve_cancels_the_appointment_and_audits(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="demo_policy")
    try:
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        result = await harness.container.approvals_service.approve(
            approval.id, decided_by="recepcion1"
        )
        appointment = await harness.container.deps.appointments.get(
            str(approval.args["appointment_id"])
        )
        assert appointment is not None
        assert appointment.status is AppointmentStatus.CANCELLED
        assert "cancelada" in result.replies[0].text
        assert result.status == ConversationStatus.BOT.value
        events = await harness.audit_events()
        assert "approval.requested" in events
        assert "approval.approved" in events
        assert "appointment.cancelled" in events
    finally:
        await harness.close()


async def test_reject_requires_reason_and_keeps_the_appointment(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="demo_policy")
    try:
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        with pytest.raises(ValueError, match="reason is required"):
            await harness.container.approvals_service.reject(
                approval.id, decided_by="recepcion1", reason="  "
            )
        result = await harness.container.approvals_service.reject(
            approval.id, decided_by="recepcion1", reason="La paciente debe llamar"
        )
        appointment = await harness.container.deps.appointments.get(
            str(approval.args["appointment_id"])
        )
        assert appointment is not None
        assert appointment.status is AppointmentStatus.SCHEDULED
        assert result.replies[0].text == MSG.approval_rejected
        assert "approval.rejected" in await harness.audit_events()
    finally:
        await harness.close()


async def test_expired_approval_apologises_and_hands_off(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, default_script="demo_policy")
    try:
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        harness.clock.advance(timedelta(minutes=16))
        results = await harness.container.approvals_service.expire_due()
        assert len(results) == 1
        assert results[0].replies[0].text == MSG.approval_expired
        assert results[0].status == ConversationStatus.HUMAN.value
        tickets = await harness.container.deps.tickets.list(conversation_id=pending.conversation_id)
        assert len(tickets) == 1
        events = await harness.audit_events()
        assert "approval.expired" in events
        assert "handoff.created" in events
    finally:
        await harness.close()


async def test_takeover_operator_message_and_return_note(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        first = await harness.send("Hola")
        await harness.container.deps.handoff_service.takeover(
            first.conversation_id, operator_id="recepcion1"
        )
        note = "Le confirmo su cita del martes a las diez."
        await harness.container.deps.handoff_service.operator_send(
            first.conversation_id, note, operator_id="recepcion1"
        )
        returned = await harness.container.deps.handoff_service.return_to_agent(
            first.conversation_id
        )
        assert returned.status is ConversationStatus.BOT
        config = {"configurable": {"thread_id": first.conversation_id}}
        snapshot = await harness.container.graph.aget_state(config)
        system_notes = [
            message.content
            for message in snapshot.values["messages"]
            if isinstance(message, SystemMessage)
        ]
        assert any(note in str(content) for content in system_notes)
        simulator = harness.simulator()
        assert any(message.text == note for message in simulator.sent)
    finally:
        await harness.close()


async def test_two_model_failures_create_exactly_one_handoff(tmp_path: Path) -> None:
    script = tmp_path / "timeout.yaml"
    script.write_text(
        "script_id: timeout\nentries:\n  - {raise: timeout}\n  - {raise: timeout}\n",
        encoding="utf-8",
    )
    harness = await AppHarness.create(
        tmp_path, fake_script_paths=[script], default_script="timeout"
    )
    try:
        first = await harness.send("Hola")
        second = await harness.send("¿Sigue ahí?")
        assert MSG.model_fallback in first.replies[0].text
        assert MSG.model_fallback in second.replies[0].text
        assert second.status == ConversationStatus.HUMAN.value
        tickets = await harness.container.deps.tickets.list(conversation_id=second.conversation_id)
        assert len(tickets) == 1
        assert (await harness.audit_events()).count("handoff.created") == 1
    finally:
        await harness.close()


async def test_closed_conversation_reopens_as_bot(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        first = await harness.send("Hola")
        await harness.container.deps.handoff_service.close(first.conversation_id)
        reopened = await harness.send("Volví a escribir")
        assert reopened.status == ConversationStatus.BOT.value
        assert "cancelada" not in reopened.replies[0].text
    finally:
        await harness.close()


async def test_thirteen_messages_in_a_minute_are_throttled(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path)
    try:
        results = []
        for index in range(13):
            results.append(await harness.send(f"Mensaje {index + 1}"))
        assert results[-1].replies[0].text == MSG.flood_notice
        entries = await harness.container.deps.audit.list(limit=1000)
        assert any(entry.event == "rate_limit.chat" for entry in entries)
    finally:
        await harness.close()
