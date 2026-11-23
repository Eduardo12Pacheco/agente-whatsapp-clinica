"""Scheduler adapters: loop lifecycle and deterministic one-shot ticks."""

from __future__ import annotations

from pathlib import Path

from clinic_whatsapp_agent.application.services.approvals_service import ApprovalsService
from clinic_whatsapp_agent.application.services.reminders_service import RemindersService
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now


async def test_reminder_scheduler_start_stop_and_run_once(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        scheduler = harness.container.reminder_scheduler
        assert scheduler.running is False
        await scheduler.start()
        assert scheduler.running is True
        await scheduler.stop()
        assert scheduler.running is False
        result = await scheduler.run_once()
        assert result.sent == 0
        assert isinstance(harness.container.reminders_service, RemindersService)
    finally:
        await harness.close()


async def test_approval_expiry_worker_start_stop(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        worker = harness.container.approval_expiry_worker
        assert worker.running is False
        await worker.start()
        assert worker.running is True
        await worker.stop()
        assert worker.running is False
        assert isinstance(harness.container.approvals_service, ApprovalsService)
    finally:
        await harness.close()
