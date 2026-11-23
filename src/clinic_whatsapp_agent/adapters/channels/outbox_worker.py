"""Outbox retry worker: drains pending rows for non-inline channels (S44/T14).

The simulator is delivered inline by :class:`OutboxService`; every other channel
(``webjs`` today) is delivered here. Retry scheduling and dead-letter audits are
owned by ``OutboxService`` so there is exactly one retry policy.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime

from clinic_whatsapp_agent.application.ports import Clock, OutboxRepository
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService

__all__ = ["OutboxWorker"]


class OutboxWorker:
    """Poll the persistent outbox and attempt every due delivery."""

    def __init__(
        self,
        outbox: OutboxRepository,
        service: OutboxService,
        clock: Clock,
        *,
        interval_s: float = 1.0,
        batch_size: int = 50,
    ) -> None:
        self._outbox = outbox
        self._service = service
        self._clock = clock
        self._interval_s = interval_s
        self._batch_size = batch_size
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        """Whether the background loop is active."""
        return self._task is not None and not self._task.done()

    async def run_once(self, *, now: datetime | None = None) -> int:
        """Deliver every due row once and return how many were claimed."""
        moment = now or self._clock.now()
        items = await self._outbox.claim_due(moment, limit=self._batch_size)
        for item in items:
            await self._service.deliver(item)
        return len(items)

    async def start(self) -> None:
        """Start the polling loop once."""
        if self.running:
            return
        self._task = asyncio.create_task(self._loop(), name="clinic-wa-outbox")

    async def stop(self) -> None:
        """Stop the polling loop."""
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def _loop(self) -> None:
        while True:
            await self.run_once()
            await asyncio.sleep(self._interval_s)
