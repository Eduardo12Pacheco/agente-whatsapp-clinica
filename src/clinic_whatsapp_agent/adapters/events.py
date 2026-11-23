"""In-process event bus with replay for the SSE endpoint (D24/S57)."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

__all__ = ["InMemoryEventBus"]

_RING_SIZE = 500


class InMemoryEventBus:
    """Publish events to live subscribers and replay the last 500 by id."""

    def __init__(self, *, ring_size: int = _RING_SIZE) -> None:
        self._events: deque[tuple[int, str, dict[str, Any]]] = deque(maxlen=ring_size)
        self._subscribers: set[asyncio.Queue[tuple[int, str, dict[str, Any]]]] = set()
        self._sequence = 0
        self._lock = asyncio.Lock()

    @property
    def sequence(self) -> int:
        """Last published event id (0 before the first publish)."""
        return self._sequence

    async def publish(self, event_type: str, payload: dict[str, Any]) -> int:
        """Append one event and fan it out to every live subscriber."""
        async with self._lock:
            self._sequence += 1
            item = (self._sequence, event_type, dict(payload))
            self._events.append(item)
            subscribers = tuple(self._subscribers)
        for queue in subscribers:
            queue.put_nowait(item)
        return item[0]

    def subscribe(
        self, last_event_id: int | None = None
    ) -> AsyncIterator[tuple[int, str, dict[str, Any]]]:
        """Yield events after ``last_event_id``, replaying the ring buffer first."""

        async def iterator() -> AsyncIterator[tuple[int, str, dict[str, Any]]]:
            queue: asyncio.Queue[tuple[int, str, dict[str, Any]]] = asyncio.Queue()
            backlog = [
                item
                for item in list(self._events)
                if last_event_id is None or item[0] > last_event_id
            ]
            self._subscribers.add(queue)
            try:
                for item in backlog:
                    yield item
                while True:
                    yield await queue.get()
            finally:
                self._subscribers.discard(queue)

        return iterator()
