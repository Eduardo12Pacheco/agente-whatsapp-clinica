"""Approval expiry worker: apology, ticket and human handoff (S20/D23)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from clinic_whatsapp_agent.domain.models import ConversationStatus
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now


async def _start_cancel(harness: AppHarness) -> str:
    await harness.send("Hola, quiero consultar mis citas")
    await harness.send("Mi cédula es la de mi registro")
    result = await harness.send("Quiero cancelar mi cita")
    assert result.approval is not None
    return result.approval.id


async def test_worker_expires_pending_approval_and_hands_off(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, now=clinic_now(hour=12), default_script="demo_policy"
    )
    try:
        approval_id = await _start_cancel(harness)
        harness.clock.advance(timedelta(minutes=16))

        results = await harness.container.approval_expiry_worker.run_once()
        assert len(results) == 1
        assert MSG.approval_expired in results[0].replies[0].text

        approval = await harness.container.deps.approvals.get(approval_id)
        assert approval is not None
        assert approval.status == "expired"

        conversation = await harness.container.deps.conversations.get(results[0].conversation_id)
        assert conversation is not None
        assert conversation.status is ConversationStatus.HUMAN

        tickets = await harness.container.deps.tickets.list(conversation_id=conversation.id)
        assert len(tickets) == 1
        assert tickets[0].reason == "approval_expired"
        assert "approval.expired" in await harness.audit_events()
        assert "handoff.created" in await harness.audit_events()

        # A second tick is a no-op.
        assert await harness.container.approval_expiry_worker.run_once() == []
    finally:
        await harness.close()


async def test_worker_leaves_unexpired_approvals_alone(tmp_path: Path) -> None:
    harness = await AppHarness.create(
        tmp_path, now=clinic_now(hour=12), default_script="demo_policy"
    )
    try:
        approval_id = await _start_cancel(harness)
        assert await harness.container.approval_expiry_worker.run_once() == []
        approval = await harness.container.deps.approvals.get(approval_id)
        assert approval is not None
        assert approval.status == "pending"
    finally:
        await harness.close()
