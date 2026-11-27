"""Approval decisions enforce the TTL at decision time (S20/T25)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from clinic_whatsapp_agent.application.dto import HandleResult
from clinic_whatsapp_agent.application.services.approvals_service import ApprovalExpired
from clinic_whatsapp_agent.domain.models import AppointmentStatus, ConversationStatus
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now


async def _start_cancel(harness: AppHarness) -> HandleResult:
    await harness.send("Hola, quiero consultar mis citas")
    await harness.send("Mi cédula es la de mi registro")
    result = await harness.send("Quiero cancelar mi cita")
    assert result.approval is not None
    return result


async def test_approve_after_ttl_expires_and_keeps_the_appointment(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, now=clinic_now(hour=12), default_script="demo_policy"
    )
    try:
        assert harness.container.approval_expiry_worker.running is False
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        appointment_id = str(approval.args["appointment_id"])
        harness.clock.advance(timedelta(minutes=16))

        # No sweep is running (`serve --no-reminders`): the decision itself must expire it.
        with pytest.raises(ApprovalExpired):
            await harness.container.approvals_service.approve(approval.id, decided_by="recepcion1")

        row = await harness.container.deps.approvals.get(approval.id)
        assert row is not None
        assert row.status == "expired"

        appointment = await harness.container.deps.appointments.get(appointment_id)
        assert appointment is not None
        assert appointment.status is AppointmentStatus.SCHEDULED

        conversation = await harness.container.deps.conversations.get(pending.conversation_id)
        assert conversation is not None
        assert conversation.status is ConversationStatus.HUMAN

        messages = await harness.container.deps.conversations.list_messages(pending.conversation_id)
        assert any(
            message.direction == "out" and MSG.approval_expired in message.body
            for message in messages
        )

        events = await harness.audit_events()
        assert "approval.expired" in events
        assert "handoff.created" in events
        assert "approval.approved" not in events

        tickets = await harness.container.deps.tickets.list(conversation_id=pending.conversation_id)
        assert len(tickets) == 1
        assert tickets[0].reason == "approval_expired"
    finally:
        await harness.close()


async def test_reject_after_ttl_expires_instead_of_rejecting(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, now=clinic_now(hour=12), default_script="demo_policy"
    )
    try:
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        appointment_id = str(approval.args["appointment_id"])
        harness.clock.advance(timedelta(minutes=16))

        with pytest.raises(ApprovalExpired):
            await harness.container.approvals_service.reject(
                approval.id, decided_by="recepcion1", reason="La paciente llamó."
            )

        row = await harness.container.deps.approvals.get(approval.id)
        assert row is not None
        assert row.status == "expired"
        assert row.reason is None

        appointment = await harness.container.deps.appointments.get(appointment_id)
        assert appointment is not None
        assert appointment.status is AppointmentStatus.SCHEDULED

        events = await harness.audit_events()
        assert "approval.expired" in events
        assert "approval.rejected" not in events
    finally:
        await harness.close()


async def test_approve_inside_ttl_still_works(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, now=clinic_now(hour=12), default_script="demo_policy"
    )
    try:
        pending = await _start_cancel(harness)
        approval = pending.approval
        assert approval is not None
        appointment_id = str(approval.args["appointment_id"])

        result = await harness.container.approvals_service.approve(
            approval.id, decided_by="recepcion1"
        )

        row = await harness.container.deps.approvals.get(approval.id)
        assert row is not None
        assert row.status == "approved"
        appointment = await harness.container.deps.appointments.get(appointment_id)
        assert appointment is not None
        assert appointment.status is AppointmentStatus.CANCELLED
        assert result.replies
        events = await harness.audit_events()
        assert "approval.approved" in events
        assert "approval.expired" not in events
    finally:
        await harness.close()
