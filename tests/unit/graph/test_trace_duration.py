"""Trace durations use a monotonic clock, never a wall-clock difference (W-P0-1)."""

from __future__ import annotations

from datetime import UTC, datetime

from clinic_whatsapp_agent.application.dto import TraceRecord
from clinic_whatsapp_agent.application.graph.trace import TraceRecorder


class _RecordingStore:
    def __init__(self) -> None:
        self.saved: TraceRecord | None = None

    async def save(self, trace: TraceRecord) -> None:
        self.saved = trace

    async def get(self, run_id: str) -> TraceRecord | None:
        return None

    async def list(
        self, *, conversation_id: str | None = None, limit: int = 50
    ) -> list[TraceRecord]:
        return []


async def test_future_run_start_never_produces_a_negative_duration() -> None:
    """A demo/frozen clock may be ahead of the host clock (W-P0-1)."""
    recorder = TraceRecorder(
        conversation_id="conv_test",
        run_id="run_test",
        model="scripted",
        started_at=datetime(2030, 1, 1, tzinfo=UTC),
    )
    recorder.add_step("ingest", duration_ms=1.0)
    store = _RecordingStore()

    await recorder.save(store)

    assert store.saved is not None
    assert store.saved.duration_ms >= 0
    assert store.saved.duration_ms < 5_000
