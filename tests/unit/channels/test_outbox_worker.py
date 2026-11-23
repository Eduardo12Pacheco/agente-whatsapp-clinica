"""Outbox retry schedule, success and dead-letter behaviour (S44/T14)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.channels.outbox_worker import OutboxWorker
from clinic_whatsapp_agent.adapters.channels.registry import ChannelRegistry
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.repositories import SqlOutboxRepository
from clinic_whatsapp_agent.application.dto import ChannelCapabilities, OutboundMessage, SendResult
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService


class _FlakyWebjs:
    name = "webjs"
    inline_delivery = False
    capabilities = ChannelCapabilities(quick_reply_buttons=False, max_text=3500)

    def __init__(self, results: list[SendResult]) -> None:
        self._results = list(results)
        self.attempts = 0

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def status(self) -> Any:
        return None

    async def send(self, msg: OutboundMessage) -> SendResult:
        del msg
        self.attempts += 1
        if self._results:
            return self._results.pop(0)
        return SendResult(ok=False, detail="not_ready", retryable=True)


def _service(
    database: tuple[Engine, sessionmaker[Session]], channel: _FlakyWebjs
) -> tuple[OutboxService, OutboxWorker, SqlOutboxRepository, HashChainedAuditLog, FrozenClock]:
    engine, session_factory = database
    repo = SqlOutboxRepository(session_factory)
    audit = HashChainedAuditLog(engine)
    clock = FrozenClock(datetime(2026, 12, 1, 12, tzinfo=UTC))
    service = OutboxService(repo, ChannelRegistry([channel]), audit, clock)  # type: ignore[arg-type]
    worker = OutboxWorker(repo, service, clock)
    return service, worker, repo, audit, clock


async def test_retry_schedule_and_success_after_three_attempts(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    channel = _FlakyWebjs(
        [
            SendResult(ok=False, detail="not_ready", retryable=True),
            SendResult(ok=False, detail="not_ready", retryable=True),
            SendResult(ok=True, external_id="wamid-1"),
        ]
    )
    service, worker, _repo, audit, clock = _service(database, channel)
    await service.enqueue(
        conversation_id="conv_1",
        channel="webjs",
        external_chat_id="593990001001@c.us",
        text="Hola",
        idempotency_key="key-1",
    )
    assert await worker.run_once() == 1
    assert channel.attempts == 1
    assert await worker.run_once() == 0  # next attempt is 1 s in the future
    clock.advance(timedelta(seconds=1))
    assert await worker.run_once() == 1
    clock.advance(timedelta(seconds=2))
    assert await worker.run_once() == 1
    assert channel.attempts == 3
    events = [entry.event for entry in await audit.list(limit=100)]
    assert list(reversed(events)) == ["outbox.failed", "outbox.failed", "outbox.sent"]


async def test_dead_letter_after_six_attempts(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    channel = _FlakyWebjs([])
    service, worker, _repo, audit, clock = _service(database, channel)
    await service.enqueue(
        conversation_id="conv_1",
        channel="webjs",
        external_chat_id="593990001001@c.us",
        text="Hola",
        idempotency_key="key-dead",
    )
    delays = [0, 1, 2, 4, 8, 16]
    for delay in delays:
        if delay:
            clock.advance(timedelta(seconds=delay))
        assert await worker.run_once() == 1
    assert channel.attempts == 6
    entries = await audit.list(limit=100)
    events = [entry.event for entry in entries]
    assert events[0] == "outbox.dead_letter"
    assert all(entry.event in {"outbox.failed", "outbox.dead_letter"} for entry in entries)
    assert await worker.run_once() == 0


async def test_worker_start_stop_is_idempotent(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    channel = _FlakyWebjs([])
    worker = _service(database, channel)[1]
    worker._interval_s = 0.01  # type: ignore[attr-defined]
    await worker.start()
    assert worker.running is True
    await worker.start()
    await asyncio.sleep(0.02)
    await worker.stop()
    assert worker.running is False
    await worker.stop()
