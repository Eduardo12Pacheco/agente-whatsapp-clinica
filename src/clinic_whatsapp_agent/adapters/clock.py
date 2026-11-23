"""Clock adapters (D15/S35): system, frozen and demo time sources."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

__all__ = ["DEMO_ANCHOR", "DemoClock", "FrozenClock", "SystemClock", "clinic_tz"]

DEMO_ANCHOR = datetime(2026, 12, 1, 9, 0, tzinfo=timezone(timedelta(hours=-5)))
_FALLBACK_TZ = timezone(timedelta(hours=-5))
TZ_NAME = "America/Guayaquil"


def clinic_tz(name: str = TZ_NAME) -> ZoneInfo | timezone:
    """Return the clinic timezone, falling back to UTC-5 when tzdata is absent."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return _FALLBACK_TZ


def _as_local(value: datetime, tz: ZoneInfo | timezone) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=tz)
    return value.astimezone(tz)


class SystemClock:
    """Wall-clock time source; values are timezone-aware (UTC)."""

    def __init__(self, tz_name: str = TZ_NAME) -> None:
        self._tz = clinic_tz(tz_name)

    @property
    def tz(self) -> ZoneInfo | timezone:
        """Clinic timezone (America/Guayaquil or a fixed UTC-5 fallback)."""
        return self._tz

    def now(self) -> datetime:
        """Current instant in UTC."""
        return datetime.now(UTC)

    def local_now(self) -> datetime:
        """Current instant in the clinic timezone."""
        return self.now().astimezone(self._tz)


class FrozenClock:
    """Deterministic clock used by tests, evaluations and screenshots."""

    def __init__(self, at: datetime, tz_name: str = TZ_NAME) -> None:
        self._tz = clinic_tz(tz_name)
        self._local = _as_local(at, self._tz)

    @property
    def tz(self) -> ZoneInfo | timezone:
        """Clinic timezone."""
        return self._tz

    def now(self) -> datetime:
        """Current instant in UTC."""
        return self._local.astimezone(UTC)

    def local_now(self) -> datetime:
        """Current instant in the clinic timezone."""
        return self._local

    def advance(self, delta: timedelta) -> None:
        """Move the clock forward (or backward) by ``delta``."""
        self._local += delta

    def set(self, at: datetime) -> None:
        """Pin the clock to a new instant."""
        self._local = _as_local(at, self._tz)


class DemoClock:
    """Demo clock: starts at 2026-12-01 09:00 and then ticks in real time."""

    def __init__(
        self,
        anchor: datetime = DEMO_ANCHOR,
        tz_name: str = TZ_NAME,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._tz = clinic_tz(tz_name)
        self._anchor = _as_local(anchor, self._tz)
        self._monotonic = monotonic
        self._t0 = monotonic()
        self._offset = timedelta(0)

    @property
    def tz(self) -> ZoneInfo | timezone:
        """Clinic timezone."""
        return self._tz

    def now(self) -> datetime:
        """Current demo instant in UTC."""
        return self.local_now().astimezone(UTC)

    def local_now(self) -> datetime:
        """Current demo instant in the clinic timezone."""
        elapsed = timedelta(seconds=self._monotonic() - self._t0)
        return self._anchor + elapsed + self._offset

    def advance(self, delta: timedelta) -> None:
        """Shift the demo time by ``delta``."""
        self._offset += delta

    def reset(self) -> None:
        """Drop the manual offset (real-time ticking keeps running)."""
        self._offset = timedelta(0)
