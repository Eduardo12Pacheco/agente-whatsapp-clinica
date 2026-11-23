"""Clock adapters (S35/D15)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from clinic_whatsapp_agent.adapters.clock import DemoClock, FrozenClock, SystemClock


def test_system_clock_is_tz_aware() -> None:
    clock = SystemClock()
    now = clock.now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)
    local = clock.local_now()
    assert local.utcoffset() == timedelta(hours=-5)
    assert local.tzinfo is not None


def test_system_clock_falls_back_without_tz_database() -> None:
    clock = SystemClock(tz_name="Not/AZone")
    assert clock.tz == timezone(timedelta(hours=-5))
    assert clock.local_now().utcoffset() == timedelta(hours=-5)


def test_frozen_clock_advances_and_sets() -> None:
    start = datetime(2026, 12, 1, 9, 0, tzinfo=ZoneInfo("America/Guayaquil"))
    clock = FrozenClock(start)
    assert clock.now() == start.astimezone(UTC)
    assert clock.local_now() == start
    clock.advance(timedelta(minutes=61))
    assert clock.local_now() == start + timedelta(minutes=61)
    clock.set(datetime(2027, 1, 2, 3, 4, tzinfo=ZoneInfo("America/Guayaquil")))
    assert clock.local_now().year == 2027
    assert clock.local_now().hour == 3


def test_frozen_clock_accepts_naive_local_time() -> None:
    clock = FrozenClock(datetime(2026, 12, 1, 9, 0))
    assert clock.local_now().hour == 9
    assert clock.now().utcoffset() == timedelta(0)
    assert clock.local_now().utcoffset() == timedelta(hours=-5)


def test_demo_clock_starts_at_the_demo_anchor_and_can_advance() -> None:
    clock = DemoClock()
    local = clock.local_now()
    assert local.year == 2026
    assert local.month == 12
    assert local.day == 1
    assert local.hour == 9
    assert local.minute in (0, 1)
    clock.advance(timedelta(hours=24))
    assert clock.local_now() >= local + timedelta(hours=24)
    clock.reset()
    reset = clock.local_now()
    assert reset.date() == local.date()
    assert reset.hour == 9


def test_demo_clock_anchor_override() -> None:
    anchor = datetime(2026, 12, 15, 8, 30, tzinfo=ZoneInfo("America/Guayaquil"))
    clock = DemoClock(anchor=anchor)
    assert clock.local_now() >= anchor
    assert clock.local_now() - anchor < timedelta(seconds=5)
