"""Pure schedule rules: opening hours, holidays, practitioners and slot generation."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import NamedTuple

from clinic_whatsapp_agent.domain.errors import ScheduleError
from clinic_whatsapp_agent.domain.models import Practitioner, Service, Slot

_SLOT_ID_PATTERN = re.compile(
    r"^(?P<practitioner>D\d{2})\|(?P<branch>[A-Z]{3})\|(?P<service>[A-Z]{3})\|"
    r"(?P<start>\d{4}-\d{2}-\d{2}T\d{2}:\d{2})$"
)
_SLOT_START_FORMAT = "%Y-%m-%dT%H:%M"
_NOON_MINUTES = 12 * 60
_WEEKDAY_COUNT = 7


@dataclass(frozen=True, slots=True)
class OpeningHours:
    """Weekly opening hours keyed by ``date.weekday()`` (0 = Monday)."""

    by_weekday: Mapping[int, tuple[time, time]]

    def __post_init__(self) -> None:
        for weekday, (opens, closes) in self.by_weekday.items():
            if not 0 <= weekday < _WEEKDAY_COUNT:
                raise ScheduleError(f"invalid weekday {weekday}")
            if opens >= closes:
                raise ScheduleError(f"opening hours for weekday {weekday} are inverted")

    def hours_for(self, day: date) -> tuple[time, time] | None:
        """Return ``(open, close)`` for ``day`` or ``None`` when closed."""
        return self.by_weekday.get(day.weekday())

    def is_open(self, day: date) -> bool:
        """Return whether the clinic opens on ``day``."""
        return self.hours_for(day) is not None


@dataclass(frozen=True, slots=True)
class Holidays:
    """Dates on which both branches stay closed."""

    dates: frozenset[date]

    def is_holiday(self, day: date) -> bool:
        """Return whether ``day`` is a declared holiday."""
        return day in self.dates

    def is_open(self, day: date) -> bool:
        """Return whether ``day`` is not a declared holiday."""
        return not self.is_holiday(day)


@dataclass(frozen=True, slots=True)
class PractitionerSchedule:
    """Weekly branch assignment for one practitioner."""

    by_weekday: Mapping[int, str]

    def branch_for(self, day: date) -> str | None:
        """Return the branch code for ``day`` or ``None`` when not working."""
        return self.by_weekday.get(day.weekday())


@dataclass(frozen=True, slots=True)
class ClinicSchedule:
    """Opening hours, holidays and every practitioner's weekly calendar."""

    opening_hours: OpeningHours
    holidays: Holidays
    practitioner_schedules: Mapping[str, PractitionerSchedule]

    def for_practitioner(self, practitioner_id: str) -> PractitionerSchedule:
        """Return the practitioner calendar or raise :class:`ScheduleError`."""
        try:
            return self.practitioner_schedules[practitioner_id]
        except KeyError as exc:
            raise ScheduleError(f"unknown practitioner {practitioner_id}") from exc

    def branch_for(self, practitioner_id: str, day: date) -> str | None:
        """Return the branch of ``practitioner_id`` on ``day`` (``None`` if off)."""
        return self.for_practitioner(practitioner_id).branch_for(day)

    def hours_for(self, day: date) -> tuple[time, time] | None:
        """Return opening hours for ``day`` or ``None`` when closed."""
        if not self.holidays.is_open(day):
            return None
        return self.opening_hours.hours_for(day)

    def is_open(self, day: date) -> bool:
        """Return whether the clinic opens on ``day``."""
        return self.hours_for(day) is not None


@dataclass(frozen=True, slots=True)
class Interval:
    """A half-open time interval used to detect appointment overlaps."""

    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        _require_aware(self.start_at, "start_at")
        _require_aware(self.end_at, "end_at")
        if self.end_at <= self.start_at:
            raise ScheduleError("interval end must be after its start")

    def overlaps(self, other: Interval) -> bool:
        """Return whether both intervals share at least one instant."""
        return self.start_at < other.end_at and other.start_at < self.end_at


class ParsedSlotId(NamedTuple):
    """Components decoded from a canonical slot identifier."""

    practitioner_id: str
    branch_code: str
    service_code: str
    start_at: datetime


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ScheduleError(f"{label} must be timezone-aware")


def _on_grid(value: datetime, grid: int) -> bool:
    if grid <= 0:
        raise ScheduleError("grid must be positive")
    return (
        value.second == 0
        and value.microsecond == 0
        and (value.hour * 60 + value.minute) % grid == 0
    )


def valid_slot(  # noqa: PLR0911, PLR0913, PLR0917
    service: Service,
    practitioner: Practitioner,
    schedule: ClinicSchedule,
    existing: Sequence[Interval],
    now: datetime,
    start_at: datetime,
    *,
    grid: int = 15,
    lead_minutes: int = 60,
) -> bool:
    """Return whether ``start_at`` is a legal slot for this service/practitioner (D16)."""
    _require_aware(now, "now")
    _require_aware(start_at, "start_at")
    if practitioner.id not in service.practitioners:
        return False
    if not _on_grid(start_at, grid):
        return False
    if start_at < now + timedelta(minutes=lead_minutes):
        return False

    day = start_at.date()
    branch = schedule.branch_for(practitioner.id, day)
    hours = schedule.hours_for(day)
    if branch is None or hours is None:
        return False

    opens, closes = hours
    if start_at.time() < opens:
        return False
    end_at = start_at + timedelta(minutes=service.duration_min)
    close_at = datetime.combine(day, closes, tzinfo=start_at.tzinfo)
    if end_at > close_at:
        return False

    candidate = Interval(start_at, end_at)
    return not any(candidate.overlaps(interval) for interval in existing)


def generate_slots(  # noqa: PLR0913, PLR0917
    service: Service,
    practitioner: Practitioner,
    schedule: ClinicSchedule,
    existing: Sequence[Interval],
    now: datetime,
    date_from: date,
    date_to: date,
    *,
    grid: int = 15,
    lead_minutes: int = 60,
    max_days: int = 60,
) -> list[Slot]:
    """Generate every valid slot in ``[date_from, date_to]``, sorted by start."""
    _require_aware(now, "now")
    if grid <= 0:
        raise ScheduleError("grid must be positive")
    if date_to < date_from:
        return []
    if (date_to - date_from).days + 1 > max_days:
        raise ScheduleError(f"date range exceeds {max_days} days")

    slots: list[Slot] = []
    day = date_from
    while day <= date_to:
        branch = schedule.branch_for(practitioner.id, day)
        hours = schedule.hours_for(day)
        if branch is not None and hours is not None:
            opens, closes = hours
            open_minutes = opens.hour * 60 + opens.minute
            first_minute = ((open_minutes + grid - 1) // grid) * grid
            close_minutes = closes.hour * 60 + closes.minute
            minute = first_minute
            while minute < close_minutes:
                hour, remaining = divmod(minute, 60)
                start_at = datetime.combine(day, time(hour, remaining), tzinfo=now.tzinfo)
                if valid_slot(
                    service,
                    practitioner,
                    schedule,
                    existing,
                    now,
                    start_at,
                    grid=grid,
                    lead_minutes=lead_minutes,
                ):
                    slots.append(
                        Slot(
                            practitioner_id=practitioner.id,
                            branch_code=branch,
                            service_code=service.code,
                            start_at=start_at,
                            duration_min=service.duration_min,
                        )
                    )
                minute += grid
        day += timedelta(days=1)

    return sorted(slots, key=lambda slot: slot.start_at)


def pick_diverse(slots: Sequence[Slot], limit: int) -> list[Slot]:
    """Pick earliest, closest to noon and latest per day/practitioner (D16)."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    if not slots:
        return []

    grouped: dict[tuple[date, str], list[Slot]] = {}
    for slot in slots:
        grouped.setdefault((slot.start_at.date(), slot.practitioner_id), []).append(slot)

    chosen: dict[Slot, None] = {}
    for group in grouped.values():
        ordered = sorted(group, key=lambda item: item.start_at)
        candidates = [
            ordered[0],
            min(
                ordered,
                key=lambda item: abs(
                    (item.start_at.hour * 60 + item.start_at.minute) - _NOON_MINUTES
                ),
            ),
            ordered[-1],
        ]
        for candidate in candidates:
            chosen.setdefault(candidate, None)

    return sorted(chosen, key=lambda slot: slot.start_at)[:limit]


def slot_id(slot: Slot) -> str:
    """Render the canonical ``practitioner|branch|service|local-start`` identifier."""
    _require_aware(slot.start_at, "slot.start_at")
    return (
        f"{slot.practitioner_id}|{slot.branch_code}|{slot.service_code}|"
        f"{slot.start_at.strftime(_SLOT_START_FORMAT)}"
    )


def parse_slot_id(value: str) -> ParsedSlotId:
    """Parse and validate a canonical slot identifier (no timezone attached)."""
    match = _SLOT_ID_PATTERN.fullmatch(value)
    if match is None:
        raise ScheduleError(f"invalid slot id {value!r}")
    try:
        start_at = datetime.strptime(match.group("start"), _SLOT_START_FORMAT)
    except ValueError as exc:
        raise ScheduleError(f"invalid slot start in {value!r}") from exc
    return ParsedSlotId(
        practitioner_id=match.group("practitioner"),
        branch_code=match.group("branch"),
        service_code=match.group("service"),
        start_at=start_at,
    )
