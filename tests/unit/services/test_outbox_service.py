"""Outbox enqueue and inline simulator delivery (D14/S44)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from clinic_whatsapp_agent.adapters.channels.registry import ChannelRegistry
from clinic_whatsapp_agent.adapters.channels.simulator import SimulatorChannel
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.application.dto import OutboxItem, SendResult
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService


class _OutboxRepo:
    def __init__(self) -> None:
        self.items: dict[str, OutboxItem] = {}
        self.retries: list[tuple[str, datetime, str]] = []
        self.dead: list[tuple[str, str]] = []

    async def enqueue(self, item: OutboxItem) -> OutboxItem:
        self.items[item.id] = item
        return item

    async def mark_sent(self, item_id: str, *, now: datetime) -> None:
        self.items[item_id] = replace(self.items[item_id], status="sent", sent_at=now)

    async def mark_retry(self, item_id: str, *, next_attempt_at: datetime, error: str) -> None:
        self.retries.append((item_id, next_attempt_at, error))

    async def mark_dead(self, item_id: str, *, error: str) -> None:
        self.dead.append((item_id, error))


class _Audit:
    def __init__(self) -> None:
        self.events: list[str] = []

    async def append(self, event: Any) -> Any:
        self.events.append(event.event)
        return event


async def test_enqueue_and_deliver_inline_to_simulator() -> None:
    repo = _OutboxRepo()
    audit = _Audit()
    channel = SimulatorChannel()
    await channel.start()
    clock = FrozenClock(datetime(2026, 12, 1, 12, tzinfo=UTC))
    service = OutboxService(repo, ChannelRegistry([channel]), audit, clock)
    item = await service.enqueue(
        conversation_id="conv_1",
        channel="simulator",
        external_chat_id="sim:593990001001",
        text="Hola",
        quick_replies=("Confirmar",),
        idempotency_key="key-1",
    )
    assert await service.deliver_inline(item) is True
    assert channel.sent[0].text == "Hola"
    assert channel.sent[0].quick_replies == ("Confirmar",)
    assert audit.events == ["outbox.sent"]


async def test_failed_send_is_scheduled_for_retry() -> None:
    repo = _OutboxRepo()
    audit = _Audit()
    channel = SimulatorChannel()
    await channel.start()

    async def failing_send(msg: Any) -> SendResult:
        del msg
        return SendResult(ok=False, detail="boom")

    channel.send = failing_send  # type: ignore[method-assign]
    clock = FrozenClock(datetime(2026, 12, 1, 12, tzinfo=UTC))
    service = OutboxService(repo, ChannelRegistry([channel]), audit, clock)
    item = await service.enqueue(
        conversation_id="conv_1",
        channel="simulator",
        external_chat_id="sim:593990001001",
        text="Hola",
    )
    assert await service.deliver_inline(item) is False
    assert len(repo.retries) == 1
    assert repo.retries[0][2] == "boom"
    assert audit.events == ["outbox.failed"]
