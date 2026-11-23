"""Typed loading of the bundled business facts and holiday calendar.

The YAML files are packaged with the distribution; the domain layer stays free
of YAML imports (application layer is allowed to depend on ``pyyaml``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from importlib.resources import files
from typing import Any, cast
from zoneinfo import ZoneInfo

import yaml

from clinic_whatsapp_agent.domain.errors import DomainError
from clinic_whatsapp_agent.domain.models import Branch, Practitioner, Service
from clinic_whatsapp_agent.domain.schedule import (
    ClinicSchedule,
    Holidays,
    OpeningHours,
    PractitionerSchedule,
)

__all__ = [
    "ClinicFacts",
    "ClinicInfo",
    "Contacts",
    "FactsError",
    "load_clinic_facts",
    "load_holidays",
]

_WEEKDAY_ALIASES = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}
_HOURS_PATTERN = re.compile(
    r"^(?P<open>[01]\d|2[0-3]):(?P<open_min>[0-5]\d)-"
    r"(?P<close>[01]\d|2[0-3]):(?P<close_min>[0-5]\d)$"
)
_POLICY_KEYS = frozenset(
    {
        "cancellation",
        "lateness",
        "minors",
        "payment",
        "insurance",
        "privacy",
        "medical_advice",
        "emergency",
    }
)


class FactsError(DomainError):
    """Raised when the bundled facts document is missing or inconsistent."""


@dataclass(frozen=True, slots=True)
class ClinicInfo:
    """Identity, city, timezone and currency of the fictional clinic."""

    name: str
    short_name: str
    city: str
    timezone: str
    currency: str


@dataclass(frozen=True, slots=True)
class Contacts:
    """Public contact channels (P0)."""

    whatsapp: str
    phone: str
    emergency: str
    email_citas: str
    email_privacidad: str
    website: str


@dataclass(frozen=True, slots=True)
class ClinicFacts:
    """Everything the domain needs to reason about the clinic."""

    clinic: ClinicInfo
    branches: tuple[Branch, ...]
    contacts: Contacts
    opening_hours: OpeningHours
    practitioners: tuple[Practitioner, ...]
    services: tuple[Service, ...]
    policies: Mapping[str, str]
    insurers: tuple[str, ...]
    holidays: Holidays
    schedule: ClinicSchedule

    @property
    def tz(self) -> ZoneInfo:
        """Return the clinic timezone as a :class:`ZoneInfo`."""
        return ZoneInfo(self.clinic.timezone)

    def branch(self, code: str) -> Branch:
        """Return the branch with ``code`` or raise :class:`KeyError`."""
        for branch in self.branches:
            if branch.code == code:
                return branch
        raise KeyError(code)

    def practitioner(self, practitioner_id: str) -> Practitioner:
        """Return the practitioner with ``practitioner_id`` or raise :class:`KeyError`."""
        for practitioner in self.practitioners:
            if practitioner.id == practitioner_id:
                return practitioner
        raise KeyError(practitioner_id)

    def service(self, code: str) -> Service:
        """Return the service with ``code`` or raise :class:`KeyError`."""
        for service in self.services:
            if service.code == code:
                return service
        raise KeyError(code)


def _require_map(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FactsError(f"{label} must be a mapping")
    return cast("Mapping[str, Any]", value)


def _require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise FactsError(f"{label} must be a list")
    return value


def _require_str(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str):
        raise FactsError(f"{label}.{key} must be a string")
    return value


def _require_int(mapping: Mapping[str, Any], key: str, label: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise FactsError(f"{label}.{key} must be an integer")
    return value


def _optional_int(mapping: Mapping[str, Any], key: str, label: str) -> int | None:
    if key not in mapping or mapping[key] is None:
        return None
    return _require_int(mapping, key, label)


def _optional_bool(mapping: Mapping[str, Any], key: str, label: str) -> bool:
    value = mapping.get(key, False)
    if not isinstance(value, bool):
        raise FactsError(f"{label}.{key} must be a boolean")
    return value


def _require_number(mapping: Mapping[str, Any], key: str, label: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FactsError(f"{label}.{key} must be a number")
    return float(value)


def _parse_hours_range(value: str, label: str) -> tuple[time, time]:
    match = _HOURS_PATTERN.fullmatch(value)
    if match is None:
        raise FactsError(f"{label} must use HH:MM-HH:MM")
    opens = time(int(match.group("open")), int(match.group("open_min")))
    closes = time(int(match.group("close")), int(match.group("close_min")))
    if opens >= closes:
        raise FactsError(f"{label} opens after it closes")
    return opens, closes


def _parse_opening_hours(raw: Any) -> OpeningHours:
    data = _require_map(raw, "hours")
    by_weekday: dict[int, tuple[time, time]] = {}
    if "mon_fri" in data:
        weekday_range = _parse_hours_range(_require_str(data, "mon_fri", "hours"), "hours.mon_fri")
        for weekday in range(5):
            by_weekday[weekday] = weekday_range
    if "sat" in data:
        by_weekday[5] = _parse_hours_range(_require_str(data, "sat", "hours"), "hours.sat")
    if "sun" in data:
        by_weekday[6] = _parse_hours_range(_require_str(data, "sun", "hours"), "hours.sun")
    if not by_weekday:
        raise FactsError("hours must declare at least one opening range")
    return OpeningHours(by_weekday=by_weekday)


def _parse_branches(raw: Any) -> tuple[Branch, ...]:
    branches = tuple(
        Branch(
            code=_require_str(item, "code", f"branches[{index}]"),
            name=_require_str(item, "name", f"branches[{index}]"),
            address=_require_str(item, "address", f"branches[{index}]"),
            lat=_require_number(item, "lat", f"branches[{index}]"),
            lon=_require_number(item, "lon", f"branches[{index}]"),
        )
        for index, item in enumerate(
            _require_map(entry, f"branches[{index}]")
            for index, entry in enumerate(_require_list(raw, "branches"))
        )
    )
    if len({branch.code for branch in branches}) != len(branches):
        raise FactsError("branch codes must be unique")
    return branches


def _parse_contacts(raw: Any) -> Contacts:
    data = _require_map(raw, "contacts")
    return Contacts(
        whatsapp=_require_str(data, "whatsapp", "contacts"),
        phone=_require_str(data, "phone", "contacts"),
        emergency=_require_str(data, "emergency", "contacts"),
        email_citas=_require_str(data, "email_citas", "contacts"),
        email_privacidad=_require_str(data, "email_privacidad", "contacts"),
        website=_require_str(data, "website", "contacts"),
    )


def _parse_schedule(raw: Any, label: str) -> dict[int, str]:
    data = _require_map(raw, label)
    schedule: dict[int, str] = {}
    for alias, branch_code in data.items():
        if alias not in _WEEKDAY_ALIASES:
            raise FactsError(f"{label} has unknown weekday {alias!r}")
        if not isinstance(branch_code, str):
            raise FactsError(f"{label}.{alias} must be a branch code")
        schedule[_WEEKDAY_ALIASES[alias]] = branch_code
    if not schedule:
        raise FactsError(f"{label} must declare at least one weekday")
    return schedule


def _parse_practitioners(raw: Any) -> tuple[Practitioner, ...]:
    practitioners = tuple(
        Practitioner(
            id=_require_str(item, "id", f"practitioners[{index}]"),
            name=_require_str(item, "name", f"practitioners[{index}]"),
            specialty=_require_str(item, "specialty", f"practitioners[{index}]"),
            schedule=_parse_schedule(
                _require_map(item.get("schedule"), f"practitioners[{index}].schedule"),
                f"practitioners[{index}].schedule",
            ),
        )
        for index, item in enumerate(
            _require_map(entry, f"practitioners[{index}]")
            for index, entry in enumerate(_require_list(raw, "practitioners"))
        )
    )
    if len({practitioner.id for practitioner in practitioners}) != len(practitioners):
        raise FactsError("practitioner ids must be unique")
    return practitioners


def _parse_services(raw: Any) -> tuple[Service, ...]:
    services: list[Service] = []
    for index, entry in enumerate(_require_list(raw, "services")):
        label = f"services[{index}]"
        item = _require_map(entry, label)
        price_raw = _require_str(item, "price_usd", label)
        try:
            price = Decimal(price_raw)
        except InvalidOperation as exc:
            raise FactsError(f"{label}.price_usd must be a decimal string") from exc
        practitioners_raw = item.get("practitioners")
        if not isinstance(practitioners_raw, list):
            raise FactsError(f"{label}.practitioners must be a list")
        practitioners = tuple(
            value if isinstance(value, str) else _raise_practitioner_type(label)
            for value in practitioners_raw
        )
        requires_raw = item.get("requires_prior", [])
        if not isinstance(requires_raw, list):
            raise FactsError(f"{label}.requires_prior must be a list")
        requires_prior = tuple(
            value if isinstance(value, str) else _raise_prerequisite_type(label)
            for value in requires_raw
        )
        services.append(
            Service(
                code=_require_str(item, "code", label),
                name=_require_str(item, "name", label),
                duration_min=_require_int(item, "duration_min", label),
                price_usd=price,
                practitioners=practitioners,
                notes=str(item.get("notes", "")),
                requires_prior=requires_prior,
                min_age=_optional_int(item, "min_age", label),
                max_age=_optional_int(item, "max_age", label),
                guardian_required=_optional_bool(item, "guardian_required", label),
                only_existing_orthodontic=_optional_bool(item, "only_existing_orthodontic", label),
            )
        )
    if len({service.code for service in services}) != len(services):
        raise FactsError("service codes must be unique")
    return tuple(services)


def _raise_practitioner_type(label: str) -> str:
    raise FactsError(f"{label}.practitioners must contain strings")


def _raise_prerequisite_type(label: str) -> str:
    raise FactsError(f"{label}.requires_prior must contain strings")


def _parse_policies(raw: Any) -> Mapping[str, str]:
    data = _require_map(raw, "policies")
    if set(data) != _POLICY_KEYS:
        missing = sorted(_POLICY_KEYS - set(data))
        extra = sorted(set(data) - _POLICY_KEYS)
        raise FactsError(f"policies keys mismatch (missing={missing}, extra={extra})")
    return {key: _require_str(data, key, "policies") for key in _POLICY_KEYS}


def _parse_insurers(raw: Any) -> tuple[str, ...]:
    return tuple(
        value if isinstance(value, str) else _raise_insurer_type()
        for value in _require_list(raw, "insurers")
    )


def _raise_insurer_type() -> str:
    raise FactsError("insurers must contain strings")


def _parse_date(value: Any, label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise FactsError(f"{label} is not an ISO date") from exc
    raise FactsError(f"{label} must be an ISO date")


def _parse_holidays(raw: Any) -> Holidays:
    data = _require_map(raw, "holidays")
    dates = frozenset(
        _parse_date(value, f"holidays[{index}]")
        for index, value in enumerate(_require_list(data.get("dates"), "holidays.dates"))
    )
    return Holidays(dates=dates)


def _build_schedule(
    opening_hours: OpeningHours,
    holidays: Holidays,
    practitioners: tuple[Practitioner, ...],
) -> ClinicSchedule:
    return ClinicSchedule(
        opening_hours=opening_hours,
        holidays=holidays,
        practitioner_schedules={
            practitioner.id: PractitionerSchedule(by_weekday=dict(practitioner.schedule))
            for practitioner in practitioners
        },
    )


def _validate_cross_references(
    branches: tuple[Branch, ...],
    practitioners: tuple[Practitioner, ...],
    services: tuple[Service, ...],
) -> None:
    branch_codes = {branch.code for branch in branches}
    practitioner_ids = {practitioner.id for practitioner in practitioners}
    for practitioner in practitioners:
        unknown = set(practitioner.schedule.values()) - branch_codes
        if unknown:
            raise FactsError(f"practitioner {practitioner.id} uses unknown branches {unknown}")
    for service in services:
        unknown = set(service.practitioners) - practitioner_ids
        if unknown:
            raise FactsError(f"service {service.code} uses unknown practitioners {unknown}")
        if not service.practitioners:
            raise FactsError(f"service {service.code} must list at least one practitioner")


def _parse_facts(data: Any, holidays: Holidays) -> ClinicFacts:
    raw = _require_map(data, "facts")
    clinic = _require_map(raw.get("clinic"), "clinic")
    timezone_name = _require_str(clinic, "timezone", "clinic")
    try:
        ZoneInfo(timezone_name)
    except Exception as exc:
        raise FactsError(f"clinic.timezone {timezone_name!r} is unknown") from exc

    branches = _parse_branches(raw.get("branches"))
    practitioners = _parse_practitioners(raw.get("practitioners"))
    services = _parse_services(raw.get("services"))
    _validate_cross_references(branches, practitioners, services)
    opening_hours = _parse_opening_hours(raw.get("hours"))

    return ClinicFacts(
        clinic=ClinicInfo(
            name=_require_str(clinic, "name", "clinic"),
            short_name=_require_str(clinic, "short_name", "clinic"),
            city=_require_str(clinic, "city", "clinic"),
            timezone=timezone_name,
            currency=_require_str(clinic, "currency", "clinic"),
        ),
        branches=branches,
        contacts=_parse_contacts(raw.get("contacts")),
        opening_hours=opening_hours,
        practitioners=practitioners,
        services=services,
        policies=_parse_policies(raw.get("policies")),
        insurers=_parse_insurers(raw.get("insurers")),
        holidays=holidays,
        schedule=_build_schedule(opening_hours, holidays, practitioners),
    )


def _read_yaml(name: str) -> Any:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath(name)
    try:
        text = resource.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FactsError(f"bundled sample data {name} is missing") from exc
    return yaml.safe_load(text)


@lru_cache(maxsize=1)
def load_holidays() -> Holidays:
    """Load and cache the bundled holiday calendar."""
    return _parse_holidays(_read_yaml("holidays.yaml"))


@lru_cache(maxsize=1)
def load_clinic_facts() -> ClinicFacts:
    """Load and cache the authoritative business facts."""
    return _parse_facts(_read_yaml("facts.yaml"), load_holidays())
