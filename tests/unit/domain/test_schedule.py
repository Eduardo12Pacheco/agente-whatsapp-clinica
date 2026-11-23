"""Tests for models and the pure schedule/slot domain."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from clinic_whatsapp_agent.domain.errors import ScheduleError
from clinic_whatsapp_agent.domain.models import (
    AppointmentStatus,
    Branch,
    Practitioner,
    Service,
    Slot,
    VerificationState,
)
from clinic_whatsapp_agent.domain.schedule import (
    ClinicSchedule,
    Holidays,
    Interval,
    OpeningHours,
    PractitionerSchedule,
    generate_slots,
    parse_slot_id,
    pick_diverse,
    slot_id,
    valid_slot,
)

TZ = ZoneInfo("America/Guayaquil")
TUESDAY = date(2026, 12, 1)
WEDNESDAY = date(2026, 12, 2)
THURSDAY = date(2026, 12, 3)
SATURDAY = date(2026, 12, 5)
SUNDAY = date(2026, 12, 6)


def _hours() -> OpeningHours:
    return OpeningHours(
        by_weekday={
            0: (time(8, 0), time(19, 0)),
            1: (time(8, 0), time(19, 0)),
            2: (time(8, 0), time(19, 0)),
            3: (time(8, 0), time(19, 0)),
            4: (time(8, 0), time(19, 0)),
            5: (time(8, 0), time(13, 0)),
        }
    )


def _holidays() -> Holidays:
    return Holidays(
        frozenset(
            {
                date(2026, 12, 25),
                date(2027, 2, 8),
                date(2027, 2, 9),
            }
        )
    )


def _schedule() -> ClinicSchedule:
    return ClinicSchedule(
        opening_hours=_hours(),
        holidays=_holidays(),
        practitioner_schedules={
            "D01": PractitionerSchedule({0: "URD", 1: "URD", 2: "URD", 3: "URD", 4: "URD"}),
            "D02": PractitionerSchedule({0: "URD", 2: "SAM", 4: "URD"}),
            "D03": PractitionerSchedule({1: "SAM", 3: "SAM", 5: "SAM"}),
            "D04": PractitionerSchedule({1: "URD", 3: "URD", 5: "URD"}),
            "D05": PractitionerSchedule({0: "SAM", 1: "SAM", 2: "SAM", 3: "SAM", 4: "SAM"}),
        },
    )


def _practitioner(identifier: str = "D01") -> Practitioner:
    branches = {
        "D01": "Odontología general",
        "D02": "Endodoncia",
        "D03": "Ortodoncia",
        "D04": "Odontopediatría",
        "D05": "Periodoncia e implantes",
    }
    return Practitioner(
        id=identifier,
        name=f"Dr. {identifier}",
        specialty=branches[identifier],
        schedule={},
    )


def _service(
    code: str = "LIM",
    duration: int = 45,
    practitioners: tuple[str, ...] = ("D01", "D05"),
) -> Service:
    return Service(
        code=code,
        name=f"Service {code}",
        duration_min=duration,
        price_usd=Decimal("40.00"),
        practitioners=practitioners,
    )


def _at(day: date, hour: int, minute: int = 0, tz: ZoneInfo = TZ) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)


NOW = _at(TUESDAY, 9, 0)


def test_verification_state_defaults_to_anonymous() -> None:
    state = VerificationState.anonymous()

    assert state.status.value == "anonymous"
    assert state.patient_id is None
    assert state.failed_attempts == 0
    assert state.locked_until is None


def test_status_enums_expose_stable_values() -> None:
    assert {status.value for status in AppointmentStatus} == {
        "scheduled",
        "completed",
        "cancelled",
        "no_show",
    }


def test_branch_and_slot_are_frozen_value_objects() -> None:
    branch = Branch(code="URD", name="Urdesa", address="Av. Ficticia 101", lat=-2.17, lon=-79.9)
    slot = Slot(
        practitioner_id="D01",
        branch_code="URD",
        service_code="LIM",
        start_at=_at(TUESDAY, 10),
        duration_min=45,
    )

    with pytest.raises(AttributeError):
        branch.name = "Other"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        slot.branch_code = "SAM"  # type: ignore[misc]


def test_valid_slot_accepts_a_slot_exactly_at_the_lead_time() -> None:
    assert valid_slot(_service(), _practitioner(), _schedule(), [], NOW, _at(TUESDAY, 10))


def test_valid_slot_rejects_inside_the_lead_time() -> None:
    later = _at(TUESDAY, 9, 1)
    assert not valid_slot(_service(), _practitioner(), _schedule(), [], later, _at(TUESDAY, 10))
    assert valid_slot(_service(), _practitioner(), _schedule(), [], later, _at(TUESDAY, 10, 15))


def test_valid_slot_requires_the_fifteen_minute_grid() -> None:
    assert not valid_slot(_service(), _practitioner(), _schedule(), [], NOW, _at(TUESDAY, 10, 7))


def test_valid_slot_rejects_sunday_and_holidays() -> None:
    assert not valid_slot(_service(), _practitioner(), _schedule(), [], NOW, _at(SUNDAY, 10))
    holiday_now = _at(date(2026, 12, 20), 9)
    assert not valid_slot(
        _service(), _practitioner(), _schedule(), [], holiday_now, _at(date(2026, 12, 25), 10)
    )


def test_saturday_lim_closes_at_thirteen() -> None:
    schedule = _schedule()
    practitioner = _practitioner("D04")
    service = _service("LIM", 45, ("D04",))

    assert valid_slot(service, practitioner, schedule, [], NOW, _at(SATURDAY, 12, 15))
    assert not valid_slot(service, practitioner, schedule, [], NOW, _at(SATURDAY, 12, 30))
    assert not valid_slot(service, practitioner, schedule, [], NOW, _at(SATURDAY, 13, 0))


def test_d02_works_at_sam_on_wednesdays_only() -> None:
    schedule = _schedule()
    d02 = _practitioner("D02")
    endo = _service("END", 90, ("D02",))

    assert schedule.branch_for("D02", WEDNESDAY) == "SAM"
    assert valid_slot(endo, d02, schedule, [], NOW, _at(WEDNESDAY, 10))
    assert not valid_slot(endo, d02, schedule, [], NOW, _at(THURSDAY, 10))


def test_service_must_list_the_practitioner() -> None:
    assert not valid_slot(
        _service("ORV", 45, ("D03",)),
        _practitioner("D01"),
        _schedule(),
        [],
        NOW,
        _at(TUESDAY, 10),
    )


def test_valid_slot_respects_existing_appointments() -> None:
    existing = [Interval(_at(TUESDAY, 10), _at(TUESDAY, 10, 30))]
    service = _service()

    assert not valid_slot(service, _practitioner(), _schedule(), existing, NOW, _at(TUESDAY, 10))
    assert valid_slot(service, _practitioner(), _schedule(), existing, NOW, _at(TUESDAY, 10, 30))


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ScheduleError, match="timezone"):
        valid_slot(
            _service(),
            _practitioner(),
            _schedule(),
            [],
            datetime(2026, 12, 1, 9, 0),
            _at(TUESDAY, 10),
        )


def test_interval_rejects_inverted_ranges() -> None:
    with pytest.raises(ScheduleError, match="after"):
        Interval(_at(TUESDAY, 10), _at(TUESDAY, 9))


def test_generate_slots_produces_sorted_valid_slots() -> None:
    slots = generate_slots(
        _service(),
        _practitioner(),
        _schedule(),
        [],
        NOW,
        TUESDAY,
        SATURDAY,
    )

    assert slots
    assert slots == sorted(slots, key=lambda slot: slot.start_at)
    for slot in slots:
        assert slot.branch_code == "URD"
        assert slot.start_at.weekday() < 6
        assert slot.start_at.minute % 15 == 0
        assert slot.start_at >= NOW
        hours = _hours().hours_for(slot.start_at.date())
        assert hours is not None
        close = slot.start_at.replace(hour=hours[1].hour, minute=hours[1].minute)
        assert slot.start_at + timedelta(minutes=slot.duration_min) <= close


def test_generate_slots_excludes_holidays_and_sundays() -> None:
    slots = generate_slots(
        _service("LIM", 45, ("D04",)),
        _practitioner("D04"),
        _schedule(),
        [],
        NOW,
        date(2026, 12, 24),
        date(2026, 12, 27),
    )

    days = {slot.start_at.date() for slot in slots}
    assert date(2026, 12, 25) not in days
    assert date(2026, 12, 27) not in days
    assert date(2026, 12, 24) in days
    assert date(2026, 12, 26) in days


def test_generate_slots_for_d03_uses_sam_and_her_weekdays() -> None:
    slots = generate_slots(
        _service("ORV", 45, ("D03",)),
        _practitioner("D03"),
        _schedule(),
        [],
        NOW,
        TUESDAY,
        SATURDAY,
    )

    assert {slot.branch_code for slot in slots} == {"SAM"}
    assert {slot.start_at.date() for slot in slots} == {TUESDAY, THURSDAY, SATURDAY}


def test_generate_slots_returns_empty_for_an_inverted_range() -> None:
    assert (
        generate_slots(
            _service(),
            _practitioner(),
            _schedule(),
            [],
            NOW,
            SATURDAY,
            TUESDAY,
        )
        == []
    )


def test_pick_diverse_returns_earliest_noon_and_latest_per_day() -> None:
    slots = [
        Slot("D01", "URD", "LIM", _at(TUESDAY, 8), 45),
        Slot("D01", "URD", "LIM", _at(TUESDAY, 11, 45), 45),
        Slot("D01", "URD", "LIM", _at(TUESDAY, 18, 0), 45),
        Slot("D01", "URD", "LIM", _at(TUESDAY, 18, 15), 45),
    ]

    picked = pick_diverse(slots, limit=10)

    assert [slot.start_at.hour for slot in picked] == [8, 11, 18]
    assert any(slot.start_at.hour == 11 and slot.start_at.minute == 45 for slot in picked)


def test_pick_diverse_respects_limit_and_groups_by_practitioner() -> None:
    slots = [
        Slot("D01", "URD", "LIM", _at(TUESDAY, 8), 45),
        Slot("D02", "URD", "END", _at(TUESDAY, 9), 90),
        Slot("D01", "URD", "LIM", _at(TUESDAY, 18), 45),
        Slot("D02", "URD", "END", _at(TUESDAY, 17), 90),
    ]

    assert len(pick_diverse(slots, limit=2)) == 2
    assert len(pick_diverse(slots, limit=10)) == 4


def test_pick_diverse_rejects_non_positive_limits() -> None:
    with pytest.raises(ValueError, match="limit"):
        pick_diverse([], limit=0)


def test_slot_id_round_trips_local_minute_precision() -> None:
    slot = Slot("D01", "URD", "LIM", _at(TUESDAY, 10), 45)

    identifier = slot_id(slot)

    assert identifier == "D01|URD|LIM|2026-12-01T10:00"
    practitioner, branch, service, start = parse_slot_id(identifier)
    assert (practitioner, branch, service) == ("D01", "URD", "LIM")
    assert start == slot.start_at.replace(tzinfo=None)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "D01|URD|LIM",
        "D01|URD|LIM|2026-12-01",
        "D01|URD|LIM|2026-12-01T10:00:00",
        "d01|URD|LIM|2026-12-01T10:00",
        "D01|URD|LIM|not-a-date",
    ],
)
def test_parse_slot_id_rejects_malformed_ids(value: str) -> None:
    with pytest.raises(ScheduleError):
        parse_slot_id(value)


def test_opening_hours_report_closed_days() -> None:
    assert _hours().hours_for(SUNDAY) is None
    assert _hours().is_open(SUNDAY) is False
    assert _hours().is_open(TUESDAY) is True
    assert _schedule().is_open(date(2026, 12, 25)) is False


def test_opening_hours_reject_invalid_weekdays() -> None:
    with pytest.raises(ScheduleError, match="weekday"):
        OpeningHours({7: (time(8, 0), time(19, 0))})


def test_opening_hours_reject_inverted_ranges() -> None:
    with pytest.raises(ScheduleError, match="inverted"):
        OpeningHours({0: (time(19, 0), time(8, 0))})


def test_unknown_practitioner_raises() -> None:
    with pytest.raises(ScheduleError, match="unknown practitioner"):
        _schedule().for_practitioner("D99")


def test_valid_slot_rejects_a_non_positive_grid() -> None:
    with pytest.raises(ScheduleError, match="grid"):
        valid_slot(_service(), _practitioner(), _schedule(), [], NOW, _at(TUESDAY, 10), grid=0)


def test_valid_slot_rejects_a_start_before_opening() -> None:
    early_now = _at(date(2026, 11, 30), 9)
    assert not valid_slot(
        _service(), _practitioner(), _schedule(), [], early_now, _at(TUESDAY, 7, 45)
    )


def test_generate_slots_rejects_a_non_positive_grid() -> None:
    with pytest.raises(ScheduleError, match="grid"):
        generate_slots(_service(), _practitioner(), _schedule(), [], NOW, TUESDAY, SATURDAY, grid=0)


def test_generate_slots_rejects_ranges_over_the_cap() -> None:
    with pytest.raises(ScheduleError, match="exceeds"):
        generate_slots(
            _service(),
            _practitioner(),
            _schedule(),
            [],
            NOW,
            date(2026, 12, 1),
            date(2027, 2, 1),
        )


def test_pick_diverse_handles_an_empty_list() -> None:
    assert pick_diverse([], limit=5) == []


def test_parse_slot_id_rejects_impossible_calendar_dates() -> None:
    with pytest.raises(ScheduleError, match="invalid slot start"):
        parse_slot_id("D01|URD|LIM|2026-13-40T10:00")
