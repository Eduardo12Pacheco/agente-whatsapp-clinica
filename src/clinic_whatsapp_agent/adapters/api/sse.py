"""Server-Sent Events stream for the operator console (D24/S57)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

__all__ = ["event_stream"]

_HEARTBEAT_S = 15.0


async def event_stream(
    bus: Any,
    last_event_id: int | None,
    *,
    heartbeat_s: float = _HEARTBEAT_S,
) -> AsyncIterator[str]:
    """Yield ``text/event-stream`` frames with replay and heartbeats."""
    yield "retry: 15000\n\n"
    iterator = bus.subscribe(last_event_id).__aiter__()
    try:
        while True:
            try:
                sequence, event_type, payload = await asyncio.wait_for(
                    iterator.__anext__(), timeout=heartbeat_s
                )
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            data = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
            yield f"id: {sequence}\nevent: {event_type}\ndata: {data}\n\n"
    finally:
        close = getattr(iterator, "aclose", None)
        if close is not None:
            await close()
