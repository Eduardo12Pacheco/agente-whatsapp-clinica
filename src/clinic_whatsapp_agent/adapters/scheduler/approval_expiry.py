"""Asyncio approval-expiry worker (S20/D23)."""

from __future__ import annotations

import asyncio
import builtins
from contextlib import suppress

from clinic_whatsapp_agent.application.dto import HandleResult
from clinic_whatsapp_agent.application.services.approvals_service import ApprovalsService

__all__ = ["ApprovalExpiryWorker"]


class ApprovalExpiryWorker:
    """Expire pending approvals and resume each graph with the apology path."""

    def __init__(self, approvals: ApprovalsService, *, interval_s: int = 30) -> None:
        self._approvals = approvals
        self._interval_s = interval_s
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        """Return whether the background loop is active."""
        return self._task is not None and not self._task.done()

    async def run_once(self) -> builtins.list[HandleResult]:
        """Expire every due approval exactly once (used by tests and ``serve``)."""
        return await self._approvals.expire_due()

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
