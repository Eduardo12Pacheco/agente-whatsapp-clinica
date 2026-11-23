"""Property tests for deterministic domain invariants."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from hypothesis import given
from hypothesis import strategies as st

from clinic_whatsapp_agent.domain.cedula import (
    check_digit,
    generate_synthetic,
    validate_cedula,
)
from clinic_whatsapp_agent.domain.models import Practitioner, Service
from clinic_whatsapp_agent.domain.schedule import (
    ClinicSchedule,
    Holidays,
    Interval,
    OpeningHours,
    PractitionerSchedule,
    generate_slots,
)


def _random_digits(rng: random.Random, count: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(count))


@given(st.integers(min_value=1, max_value=50))
def test_generated_synthetic_cedulas_always_validate(count: int) -> None:
    rng = random.Random(20261122 + count)
    for _ in range(count):
        generated = generate_synthetic(rng)
        assert validate_cedula(generated, synthetic_ok=True)
        assert generated[:2] == "28"


@given(st.data())
def test_changing_any_significant_digit_changes_the_check_digit(data: st.DataObject) -> None:
    rng = random.Random(data.draw(st.integers(min_value=0, max_value=1_000_000)))
    first9 = _random_digits(rng, 9)
    position = data.draw(st.integers(min_value=0, max_value=8))
    replacement = data.draw(
        st.integers(min_value=0, max_value=9).filter(lambda digit: digit != int(first9[position]))
    )

    flipped = first9[:position] + str(replacement) + first9[position + 1 :]

    assert check_digit(flipped) != check_digit(first9)


@given(st.integers(min_value=0, max_value=999_999_999))
def test_check_digit_is_a_digit(seed: int) -> None:
    rng = random.Random(seed)
    first9 = _random_digits(rng, 9)

    assert check_digit(first9) in range(10)


TZ = ZoneInfo("America/Guayaquil")


def _clinic_schedule() -> ClinicSchedule:
    hours = OpeningHours(
        by_weekday={
            0: (time(8, 0), time(19, 0)),
            1: (time(8, 0), time(19, 0)),
            2: (time(8, 0), time(19, 0)),
            3: (time(8, 0), time(19, 0)),
            4: (time(8, 0), time(19, 0)),
            5: (time(8, 0), time(13, 0)),
        }
    )
    return ClinicSchedule(
        opening_hours=hours,
        holidays=Holidays(frozenset({date(2026, 12, 25), date(2027, 2, 8), date(2027, 2, 9)})),
        practitioner_schedules={
            "D01": PractitionerSchedule({0: "URD", 1: "URD", 2: "URD", 3: "URD", 4: "URD"}),
        },
    )


def _lim() -> Service:
    return Service(
        code="LIM",
        name="Limpieza dental",
        duration_min=45,
        price_usd=Decimal("40.00"),
        practitioners=("D01",),
    )


D01 = Practitioner(id="D01", name="Dra. Mendoza", specialty="General", schedule={})
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


@given(
    date_from=st.dates(min_value=date(2026, 12, 1), max_value=date(2026, 12, 20)),
    span=st.integers(min_value=0, max_value=10),
)
def test_every_generated_slot_satisfies_the_invariants(date_from: date, span: int) -> None:
    slots = generate_slots(
        _lim(), D01, _clinic_schedule(), [], NOW, date_from, date_from + timedelta(days=span)
    )

    for slot in slots:
        assert slot.start_at.minute % 15 == 0
        assert slot.start_at.second == 0
        assert slot.start_at.date().weekday() != 6
        assert slot.start_at.date() != date(2026, 12, 25)
        assert slot.start_at >= NOW + timedelta(minutes=60)
        hours = _clinic_schedule().hours_for(slot.start_at.date())
        assert hours is not None
        assert slot.start_at.time() >= hours[0]
        close = datetime.combine(slot.start_at.date(), hours[1], tzinfo=TZ)
        assert slot.start_at + timedelta(minutes=slot.duration_min) <= close
        assert slot.branch_code == "URD"


@given(
    start_hour=st.integers(min_value=9, max_value=16),
    start_minute=st.sampled_from([0, 15, 30, 45]),
    duration=st.sampled_from([15, 30, 45, 60, 90]),
)
def test_generated_slots_never_overlap_existing_intervals(
    start_hour: int, start_minute: int, duration: int
) -> None:
    start = datetime(2026, 12, 1, start_hour, start_minute, tzinfo=TZ)
    existing = [Interval(start, start + timedelta(minutes=duration))]

    slots = generate_slots(
        _lim(), D01, _clinic_schedule(), existing, NOW, date(2026, 12, 1), date(2026, 12, 1)
    )

    for slot in slots:
        assert not existing[0].overlaps(
            Interval(slot.start_at, slot.start_at + timedelta(minutes=slot.duration_min))
        )


@given(day=st.dates(min_value=date(2027, 2, 8), max_value=date(2027, 2, 9)))
def test_declared_holidays_are_never_open(day: date) -> None:
    assert not _clinic_schedule().is_open(day)
