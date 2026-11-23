"""S56: concurrent appends keep the audit chain valid and complete."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import make_engine, upgrade
from clinic_whatsapp_agent.application.dto import AuditEvent

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


async def test_two_hundred_events_from_eight_threads_keep_the_chain(tmp_path: Path) -> None:
    path = tmp_path / "audit.sqlite"
    upgrade(path)
    engine = make_engine(path)
    audit = HashChainedAuditLog(engine)

    def append(index: int) -> None:
        audit.append_sync(
            AuditEvent(
                ts=NOW + timedelta(milliseconds=index),
                actor_type="system",
                actor_id=f"worker-{index % 8}",
                event="load.test",
                details={"index": index},
            )
        )

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(append, range(200)))

        status = await audit.verify()
        assert status.ok is True
        assert status.count == 200
        assert audit.count_sync() == 200
    finally:
        engine.dispose()
