"""Asyncio reminder scheduler used by ``serve`` and ``chat --with-reminders`` (D23)."""

from __future__ import annotations

import asyncio
from contextlib import suppress

from clinic_whatsapp_agent.application.services.reminders_service import (
    ReminderRun,
    RemindersService,
)

__all__ = ["ReminderScheduler"]


class ReminderScheduler:
    """Scan the reminders table every ``interval_s`` seconds without APScheduler."""

    def __init__(self, service: RemindersService, *, interval_s: int = 30) -> None:
        self._service = service
        self._interval_s = interval_s
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        """Return whether the background loop is active."""
        return self._task is not None and not self._task.done()

    async def run_once(self) -> ReminderRun:
        """Run exactly one due scan (used by tests and ``reminders run-due``)."""
        return await self._service.run_due()

    async def start(self) -> None:
        """Start the background loop (idempotent)."""
        if self.running:
            return
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Cancel the background loop and wait for it to finish."""
        task = self._task
        self._task = None
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self._interval_s)
            await self.run_once()
