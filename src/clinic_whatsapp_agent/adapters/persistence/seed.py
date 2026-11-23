"""Deterministic synthetic dataset and idempotent seeding (D17, S34).

Everything is generated from ``random.Random(20261122)`` and the bundled YAML
fixtures; no Faker and no network. The generator writes the catalog, 60 patients
(8 minors with guardians), one P3 clinical record per patient, 90 appointments
consistent with the schedule, the P0008 change row, reminders for future
scheduled appointments and the ``seed.loaded`` audit event.

``seed`` is idempotent: every row has a deterministic identifier and is merged,
so running it twice produces the same tables (and no second audit row).
"""

from __future__ import annotations

import hashlib
import json
import random
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files
from typing import Any, cast

import yaml
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentChangeTable,
    AppointmentTable,
    BranchTable,
    ClinicalRecordTable,
    PatientTable,
    PractitionerTable,
    ReminderTable,
    ServiceTable,
    UserTable,
)
from clinic_whatsapp_agent.application.dto import AuditEvent
from clinic_whatsapp_agent.application.facts import ClinicFacts, load_clinic_facts
from clinic_whatsapp_agent.domain.cedula import generate_synthetic
from clinic_whatsapp_agent.domain.models import (
    AppointmentStatus,
    Branch,
    Practitioner,
    Service,
    age_on,
)
from clinic_whatsapp_agent.domain.schedule import ClinicSchedule

__all__ = [
    "DEMO_USERS",
    "NamePools",
    "NewPatientSpec",
    "PersonaAppointment",
    "PersonaSpec",
    "SeedReport",
    "canonical_dataset",
    "create_demo_users",
    "dataset_digest",
    "load_names",
    "load_new_patients",
    "load_personas",
    "reminder_due_at",
    "seed",
]

SEED = 20261122
DEMO_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
DEMO_NOW_LOCAL_ISO = "2026-12-01T09:00"
_MINOR_COUNT = 8
_ADULT_AGE = 18
_MIN_GIVEN_NAMES = 40
_MIN_SURNAMES = 60
_PAST_COMPLETED_MAX = 70
_PAST_CANCELLED_MAX = 85
_FUTURE_SCHEDULED_MAX = 90
_PATIENT_COUNT = 60
_APPOINTMENT_COUNT = 90
_PAST_GENERATED = 27
_FUTURE_GENERATED = _APPOINTMENT_COUNT - 14 - _PAST_GENERATED
_PAST_START = date(2026, 11, 15)
_PAST_END = date(2026, 11, 30)
_FUTURE_START = date(2026, 12, 1)
_FUTURE_END = date(2026, 12, 31)
_LEAD_HOURS = 24
_GENERATED_PERSONA_APPOINTMENTS = 14
_MAX_UPCOMING = 3
_STANDARD_SERVICES = ("CON", "LIM", "RES", "EXT", "PER", "IMV", "ORV", "BLA", "PED")
_DEMO_USER_ROLES = (("recepcion", "recepcion"), ("clinician", "clinician"), ("admin", "admin"))
DEMO_USERS = tuple(username for username, _role in _DEMO_USER_ROLES)


# --------------------------------------------------------------------------- fixtures


@dataclass(frozen=True, slots=True)
class NamePools:
    """Given names grouped by sex plus the Ecuadorian surname pool."""

    female: tuple[str, ...]
    male: tuple[str, ...]
    surnames: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PersonaAppointment:
    """One fixed appointment of a demo persona."""

    service_code: str
    practitioner_id: str
    branch_code: str
    start: str
    status: str


@dataclass(frozen=True, slots=True)
class PersonaChange:
    """One fixed ``appointment_changes`` row of a demo persona."""

    kind: str
    at: str


@dataclass(frozen=True, slots=True)
class PersonaSpec:
    """Overrides applied to a generated patient (D17)."""

    id: str
    full_name: str
    sex: str
    birth_date: date
    preferred_branch: str
    insurer: str | None = None
    guardian_name: str | None = None
    appointments: tuple[PersonaAppointment, ...] = ()
    changes: tuple[PersonaChange, ...] = ()


@dataclass(frozen=True, slots=True)
class NewPatientSpec:
    """A registration-only persona (never seeded into the database)."""

    full_name: str
    sex: str
    birth_date: date
    cedula: str
    preferred_branch: str
    insurer: str | None = None
    guardian_name: str | None = None
    guardian_cedula: str | None = None


@dataclass(frozen=True, slots=True)
class SeedReport:
    """Counts produced by one ``seed`` run (identical on an idempotent rerun)."""

    branches: int
    practitioners: int
    services: int
    patients: int
    minors: int
    clinical_records: int
    appointments: int
    reminders: int
    appointment_changes: int
    inserted_rows: int = 0
    reset: bool = False

    def format_counts(self) -> str:
        """Render the deterministic count line printed by the CLI and tests."""
        return (
            f"branches={self.branches} practitioners={self.practitioners} "
            f"services={self.services} patients={self.patients} minors={self.minors} "
            f"clinical_records={self.clinical_records} appointments={self.appointments} "
            f"reminders={self.reminders} appointment_changes={self.appointment_changes}"
        )


def _read_yaml(name: str) -> Any:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath(name)
    return yaml.safe_load(resource.read_text(encoding="utf-8"))


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a mapping")
    return cast("Mapping[str, Any]", value)


def _require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return value


def _require_str(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label}.{key} must be a non-empty string")
    return value


def _optional_str(mapping: Mapping[str, Any], key: str) -> str | None:
    value = mapping.get(key)
    return value if isinstance(value, str) and value else None


def _iso_date(value: Any, label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"{label} must be an ISO date")


@lru_cache(maxsize=1)
def load_names() -> NamePools:
    """Load and validate the bundled deterministic name pools."""
    raw = _require_mapping(_read_yaml("names.yaml"), "names")
    given = _require_mapping(raw.get("given_names"), "names.given_names")
    female = tuple(
        str(name) for name in _require_list(given.get("F"), "names.given_names.F") if name
    )
    male = tuple(str(name) for name in _require_list(given.get("M"), "names.given_names.M") if name)
    surnames = tuple(str(name) for name in _require_list(raw.get("surnames"), "names.surnames"))
    if (
        len(female) < _MIN_GIVEN_NAMES
        or len(male) < _MIN_GIVEN_NAMES
        or len(surnames) < _MIN_SURNAMES
    ):
        raise ValueError("names.yaml must contain >= 40 given names per sex and >= 60 surnames")
    return NamePools(female=female, male=male, surnames=surnames)


@lru_cache(maxsize=1)
def load_personas() -> tuple[PersonaSpec, ...]:
    """Load the fixed demo personas (P0001-P0009)."""
    raw = _require_mapping(_read_yaml("personas.yaml"), "personas")
    personas: list[PersonaSpec] = []
    for index, entry in enumerate(_require_list(raw.get("personas"), "personas.personas")):
        label = f"personas[{index}]"
        item = _require_mapping(entry, label)
        appointments: list[PersonaAppointment] = []
        for appointment_index, appointment in enumerate(
            _require_list(item.get("appointments", []), f"{label}.appointments")
        ):
            appointment_label = f"{label}.appointments[{appointment_index}]"
            entry_map = _require_mapping(appointment, appointment_label)
            appointments.append(
                PersonaAppointment(
                    service_code=_require_str(entry_map, "service_code", appointment_label),
                    practitioner_id=_require_str(entry_map, "practitioner_id", appointment_label),
                    branch_code=_require_str(entry_map, "branch_code", appointment_label),
                    start=_require_str(entry_map, "start", appointment_label),
                    status=_require_str(entry_map, "status", appointment_label),
                )
            )
        changes: list[PersonaChange] = []
        for change_index, change in enumerate(
            _require_list(item.get("changes", []), f"{label}.changes")
        ):
            change_label = f"{label}.changes[{change_index}]"
            change_map = _require_mapping(change, change_label)
            changes.append(
                PersonaChange(
                    kind=_require_str(change_map, "kind", change_label),
                    at=_require_str(change_map, "at", change_label),
                )
            )
        personas.append(
            PersonaSpec(
                id=_require_str(item, "id", label),
                full_name=_require_str(item, "full_name", label),
                sex=_require_str(item, "sex", label),
                birth_date=_iso_date(item.get("birth_date"), f"{label}.birth_date"),
                preferred_branch=_require_str(item, "preferred_branch", label),
                insurer=_optional_str(item, "insurer"),
                guardian_name=_optional_str(item, "guardian_name"),
                appointments=tuple(appointments),
                changes=tuple(changes),
            )
        )
    return tuple(personas)


@lru_cache(maxsize=1)
def load_new_patients() -> tuple[NewPatientSpec, ...]:
    """Load the two registration-only personas."""
    raw = _require_mapping(_read_yaml("new_patients.yaml"), "new_patients")
    patients: list[NewPatientSpec] = []
    for index, entry in enumerate(_require_list(raw.get("patients"), "new_patients.patients")):
        label = f"new_patients[{index}]"
        item = _require_mapping(entry, label)
        patients.append(
            NewPatientSpec(
                full_name=_require_str(item, "full_name", label),
                sex=_require_str(item, "sex", label),
                birth_date=_iso_date(item.get("birth_date"), f"{label}.birth_date"),
                cedula=_require_str(item, "cedula", label),
                preferred_branch=_require_str(item, "preferred_branch", label),
                insurer=_optional_str(item, "insurer"),
                guardian_name=_optional_str(item, "guardian_name"),
                guardian_cedula=_optional_str(item, "guardian_cedula"),
            )
        )
    return tuple(patients)


# --------------------------------------------------------------------------- helpers


def reminder_due_at(start_at: datetime, lead_hours: int = _LEAD_HOURS) -> datetime:
    """Return ``start_at - lead_hours`` (reused by the reminder service in T11)."""
    return start_at - timedelta(hours=lead_hours)


def _slug(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(char for char in decomposed if not unicodedata.combining(char))
    cleaned = "".join(char.lower() if char.isalnum() else " " for char in ascii_only)
    return ".".join(part for part in cleaned.split() if part)


def _local_dt(value: str, tz: Any) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed


def _at(day: date, hour: int, minute: int, tz: Any) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=tz)


def _count(session: Session, table: Any) -> int:
    value = session.scalar(select(func.count()).select_from(table))
    return int(value or 0)


def _engine_of(session_factory: sessionmaker[Session]) -> Engine:
    return cast("Engine", session_factory.kw["bind"])


def _weighted_status(rng: random.Random, *, past: bool) -> AppointmentStatus:
    roll = rng.randint(1, 100)
    if past:
        if roll <= _PAST_COMPLETED_MAX:
            return AppointmentStatus.COMPLETED
        if roll <= _PAST_CANCELLED_MAX:
            return AppointmentStatus.CANCELLED
        return AppointmentStatus.NO_SHOW
    return (
        AppointmentStatus.SCHEDULED
        if roll <= _FUTURE_SCHEDULED_MAX
        else AppointmentStatus.CANCELLED
    )


# --------------------------------------------------------------------------- patients


@dataclass(slots=True)
class _PatientDraft:
    id: str
    full_name: str
    sex: str
    birth_date: date
    preferred_branch: str
    insurer: str | None
    guardian_name: str | None
    guardian_cedula: str | None = None
    cedula: str = ""
    email: str = ""


def _guardian_cedula(rng: random.Random, used: set[str]) -> str:
    while True:
        value = generate_synthetic(rng)
        if value not in used:
            used.add(value)
            return value


def _build_patient_drafts(rng: random.Random, facts: ClinicFacts) -> list[_PatientDraft]:
    names = load_names()
    personas = {persona.id: persona for persona in load_personas()}
    generated_minors = _MINOR_COUNT - len(personas_minor_ids())
    minor_ids = set(rng.sample(range(10, _PATIENT_COUNT + 1), generated_minors))
    drafts: list[_PatientDraft] = []
    for number in range(1, _PATIENT_COUNT + 1):
        patient_id = f"P{number:04d}"
        persona = personas.get(patient_id)
        if persona is not None:
            drafts.append(
                _PatientDraft(
                    id=patient_id,
                    full_name=persona.full_name,
                    sex=persona.sex,
                    birth_date=persona.birth_date,
                    preferred_branch=persona.preferred_branch,
                    insurer=persona.insurer,
                    guardian_name=persona.guardian_name,
                )
            )
            continue

        sex = rng.choice(("F", "M"))
        given = names.female if sex == "F" else names.male
        first = rng.choice(given)
        middle = rng.choice(given)
        surnames = rng.sample(names.surnames, 2)
        full_name = f"{first} {middle} {surnames[0]} {surnames[1]}"
        is_minor = number in minor_ids
        age = rng.randint(3, 17) if is_minor else rng.randint(18, 75)
        birth_date = date(2026 - age, rng.randint(1, 11), rng.randint(1, 28))
        guardian = None
        if is_minor:
            guardian = (
                f"{rng.choice(names.female)} {rng.choice(names.female)} "
                f"{rng.choice(names.surnames)}"
            )
        drafts.append(
            _PatientDraft(
                id=patient_id,
                full_name=full_name,
                sex=sex,
                birth_date=birth_date,
                preferred_branch=rng.choice(("URD", "SAM")),
                insurer=rng.choice((None, None, *facts.insurers)),
                guardian_name=guardian,
            )
        )

    used_emails: set[str] = set()
    used_cedulas: set[str] = set()
    for draft in drafts:
        if draft.guardian_name is not None:
            draft.guardian_cedula = _guardian_cedula(rng, used_cedulas)
    for draft in drafts:
        while True:
            cedula = generate_synthetic(rng)
            if cedula not in used_cedulas:
                used_cedulas.add(cedula)
                draft.cedula = cedula
                break
    for draft in drafts:
        slug = _slug(draft.full_name)
        email = f"{slug}@paciente.example"
        if email in used_emails:
            email = f"{slug}.{draft.id.lower()}@paciente.example"
        used_emails.add(email)
        draft.email = email
    return drafts


def personas_minor_ids() -> frozenset[str]:
    """Return persona ids that are minors on the demo date."""
    reference = date(2026, 12, 1)
    return frozenset(
        persona.id
        for persona in load_personas()
        if age_on(persona.birth_date, reference) < _ADULT_AGE
    )


def _patient_row(  # noqa: PLR0913 - explicit deterministic row fields
    draft: _PatientDraft,
    *,
    cedula: str,
    email: str,
    consent_at: datetime,
    phone: str,
    created_at: datetime,
) -> PatientTable:
    return PatientTable(
        id=draft.id,
        full_name=draft.full_name,
        cedula=cedula,
        birth_date=draft.birth_date,
        sex=draft.sex,
        phone=phone,
        email=email,
        guardian_name=draft.guardian_name,
        guardian_cedula=draft.guardian_cedula,
        consent_lopdp_at=consent_at,
        consent_text_version="2026-11",
        created_at=created_at,
        preferred_branch=draft.preferred_branch,
        insurer=draft.insurer,
        has_referral=draft.id in {"P0011", "P0012"},
        reminder_opt_in=True,
    )


# --------------------------------------------------------------------------- appointments


@dataclass(slots=True)
class _DraftAppointment:
    id: str
    patient_id: str
    practitioner_id: str
    branch_code: str
    service_code: str
    start_at: datetime
    duration_min: int
    status: AppointmentStatus


def _days(start: date, end: date, schedule: ClinicSchedule) -> list[date]:
    days: list[date] = []
    current = start
    while current <= end:
        if schedule.is_open(current):
            days.append(current)
        current += timedelta(days=1)
    return days


def _allowed_services(patient: _PatientDraft, day: date, facts: ClinicFacts) -> list[Service]:
    age = age_on(patient.birth_date, day)
    allowed: list[Service] = []
    for service in facts.services:
        if service.code not in _STANDARD_SERVICES:
            continue
        if service.min_age is not None and age < service.min_age:
            continue
        if service.max_age is not None and age >= service.max_age:
            continue
        if service.guardian_required and patient.guardian_name is None:
            continue
        allowed.append(service)
    return allowed


def _intersects(
    busy: Mapping[str, list[tuple[datetime, datetime]]],
    key: str,
    start_at: datetime,
    end_at: datetime,
) -> bool:
    return any(
        start_at < other_end and other_start < end_at
        for other_start, other_end in busy.get(key, [])
    )


def _reserve(
    busy: dict[str, list[tuple[datetime, datetime]]],
    key: str,
    start_at: datetime,
    end_at: datetime,
) -> None:
    busy.setdefault(key, []).append((start_at, end_at))


def _pick_generated_appointments(  # noqa: PLR0915
    rng: random.Random,
    drafts: Sequence[_PatientDraft],
    facts: ClinicFacts,
    reserved: Sequence[_DraftAppointment],
) -> list[_DraftAppointment]:
    tz = facts.tz
    personas = {persona.id: persona for persona in load_personas()}
    generated_pool = [draft for draft in drafts if draft.id not in personas]
    past_days = _days(_PAST_START, _PAST_END, facts.schedule)
    future_days = _days(_FUTURE_START, _FUTURE_END, facts.schedule)
    practitioner_busy: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    patient_busy: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    for existing in reserved:
        existing_end = existing.start_at + timedelta(minutes=existing.duration_min)
        _reserve(practitioner_busy, existing.practitioner_id, existing.start_at, existing_end)
        _reserve(patient_busy, existing.patient_id, existing.start_at, existing_end)
    scheduled_upcoming: dict[str, int] = defaultdict(int)
    counter = _GENERATED_PERSONA_APPOINTMENTS + 1
    appointments: list[_DraftAppointment] = []

    for index in range(_PAST_GENERATED + _FUTURE_GENERATED):
        is_past = index < _PAST_GENERATED
        days = past_days if is_past else future_days
        placed = False
        for _attempt in range(600):
            patient = rng.choice(generated_pool)
            if not is_past and scheduled_upcoming[patient.id] >= _MAX_UPCOMING:
                continue
            day = rng.choice(days)
            services = _allowed_services(patient, day, facts)
            if not services:
                continue
            service = rng.choice(services)
            candidates = [
                practitioner_id
                for practitioner_id in service.practitioners
                if facts.schedule.branch_for(practitioner_id, day) is not None
            ]
            if not candidates:
                continue
            practitioner_id = rng.choice(candidates)
            branch_code = cast("str", facts.schedule.branch_for(practitioner_id, day))
            hours = facts.schedule.hours_for(day)
            if hours is None:
                continue
            opens, closes = hours
            open_minutes = opens.hour * 60 + opens.minute
            close_minutes = closes.hour * 60 + closes.minute
            first = ((open_minutes + 14) // 15) * 15
            last = ((close_minutes - service.duration_min) // 15) * 15
            if last < first:
                continue
            minute = rng.randrange(first, last + 1, 15)
            hour, remainder = divmod(minute, 60)
            start_at = _at(day, hour, remainder, tz)
            end_at = start_at + timedelta(minutes=service.duration_min)
            if _intersects(practitioner_busy, practitioner_id, start_at, end_at):
                continue
            if _intersects(patient_busy, patient.id, start_at, end_at):
                continue
            status = _weighted_status(rng, past=is_past)
            _reserve(practitioner_busy, practitioner_id, start_at, end_at)
            _reserve(patient_busy, patient.id, start_at, end_at)
            if not is_past and status is AppointmentStatus.SCHEDULED:
                scheduled_upcoming[patient.id] += 1
            appointments.append(
                _DraftAppointment(
                    id=f"appt_seed_{counter:04d}",
                    patient_id=patient.id,
                    practitioner_id=practitioner_id,
                    branch_code=branch_code,
                    service_code=service.code,
                    start_at=start_at,
                    duration_min=service.duration_min,
                    status=status,
                )
            )
            counter += 1
            placed = True
            break
        if not placed:
            raise RuntimeError(f"could not place generated appointment #{index}")
    return appointments


def _persona_appointments(
    facts: ClinicFacts,
) -> tuple[list[_DraftAppointment], list[tuple[str, str, datetime]]]:
    tz = facts.tz
    appointments: list[_DraftAppointment] = []
    changes: list[tuple[str, str, datetime]] = []
    counter = 1
    for persona in load_personas():
        ids: list[str] = []
        for spec in persona.appointments:
            service = facts.service(spec.service_code)
            start_at = _local_dt(spec.start, tz)
            appointment_id = f"appt_seed_{counter:04d}"
            counter += 1
            ids.append(appointment_id)
            appointments.append(
                _DraftAppointment(
                    id=appointment_id,
                    patient_id=persona.id,
                    practitioner_id=spec.practitioner_id,
                    branch_code=spec.branch_code,
                    service_code=spec.service_code,
                    start_at=start_at,
                    duration_min=service.duration_min,
                    status=AppointmentStatus(spec.status),
                )
            )
        for change in persona.changes:
            if not ids:
                raise ValueError(f"persona {persona.id} declares a change without appointments")
            changes.append((ids[0], change.kind, _local_dt(change.at, tz)))
    if len(appointments) != _GENERATED_PERSONA_APPOINTMENTS:
        raise ValueError(
            f"personas.yaml must declare {_GENERATED_PERSONA_APPOINTMENTS} appointments, "
            f"found {len(appointments)}"
        )
    return appointments, changes


def _assert_persona_no_overlap(appointments: Sequence[_DraftAppointment]) -> None:
    busy: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    for appointment in appointments:
        start_at = appointment.start_at
        end_at = start_at + timedelta(minutes=appointment.duration_min)
        for key in (f"p:{appointment.practitioner_id}", f"x:{appointment.patient_id}"):
            if _intersects(busy, key, start_at, end_at):
                raise ValueError(f"seeded persona appointments overlap for {key}")
            _reserve(busy, key, start_at, end_at)


# --------------------------------------------------------------------------- seed


def _clinical_row(patient_id: str, rng: random.Random, tz: Any) -> ClinicalRecordTable:
    allergies = rng.choice(
        (
            "Alergia a la penicilina",
            "Alergia a la penicilina; tolera amoxicilina",
            "Alergia a la penicilina y a los AINEs",
        )
    )
    plan = rng.choice(
        (
            "Plan: endodoncia pieza 36",
            "Plan: endodoncia pieza 36 y restauración 47",
            "Plan: endodoncia pieza 36; control en 21 días",
        )
    )
    notes = rng.choice(
        (
            "Paciente colaborador; sin hallazgos fuera del plan.",
            "Se recomienda control de higiene y próxima revisión.",
            "Sensibilidad reportada en el sector posterior.",
        )
    )
    diagnosis = rng.choice(
        (
            "Pulpitis irreversible en pieza 36",
            "Caries oclusal en pieza 47",
            "Gingivitis leve generalizada",
        )
    )
    return ClinicalRecordTable(
        id=f"clin_{patient_id}",
        patient_id=patient_id,
        allergies=allergies,
        treatment_plan=plan,
        notes=notes,
        last_diagnosis=diagnosis,
        updated_at=datetime(2026, 11, 14, 10, 0, tzinfo=tz),
    )


def seed(  # noqa: PLR0912, PLR0915 - one deterministic dataset pass
    session_factory: sessionmaker[Session],
    *,
    reset: bool = False,
    now: datetime | None = None,
) -> SeedReport:
    """Load the deterministic synthetic dataset (idempotent, D17/S34)."""
    facts = load_clinic_facts()
    tz = facts.tz
    rng = random.Random(SEED)  # noqa: S311 - deterministic demo data, not secrets
    seed_now = now or DEMO_NOW
    created_at = datetime(2026, 11, 10, 9, 0, tzinfo=tz)
    persona_appointments, persona_changes = _persona_appointments(facts)
    _assert_persona_no_overlap(persona_appointments)
    drafts = _build_patient_drafts(rng, facts)
    generated = _pick_generated_appointments(rng, drafts, facts, persona_appointments)
    appointments = [*persona_appointments, *generated]
    if len(appointments) != _APPOINTMENT_COUNT:
        raise RuntimeError(f"expected {_APPOINTMENT_COUNT} appointments, got {len(appointments)}")

    if reset:
        with session_factory() as session:
            for table in (
                AppointmentChangeTable,
                ReminderTable,
                AppointmentTable,
                ClinicalRecordTable,
                PatientTable,
                BranchTable,
                PractitionerTable,
                ServiceTable,
            ):
                session.execute(delete(table))
            session.commit()

    inserted = 0
    with session_factory() as session:
        for branch in facts.branches:
            inserted += _merge_if_new(session, BranchTable, branch.code, _branch_row(branch, facts))
        for practitioner in facts.practitioners:
            inserted += _merge_if_new(
                session, PractitionerTable, practitioner.id, _practitioner_row(practitioner)
            )
        for service in facts.services:
            inserted += _merge_if_new(session, ServiceTable, service.code, _service_row(service))
        used_emails: set[str] = set()
        for draft in drafts:
            phone = _phone_for(draft.id)
            email = draft.email
            if not email:
                slug = _slug(draft.full_name)
                email = f"{slug}@paciente.example"
                if email in used_emails:
                    email = f"{slug}.{draft.id.lower()}@paciente.example"
            used_emails.add(email)
            consent_at = _consent_at(rng, tz)
            inserted += _merge_if_new(
                session,
                PatientTable,
                draft.id,
                _patient_row(
                    draft,
                    cedula=draft.cedula,
                    email=email,
                    consent_at=consent_at,
                    phone=phone,
                    created_at=created_at,
                ),
            )
            inserted += _merge_if_new(
                session, ClinicalRecordTable, f"clin_{draft.id}", _clinical_row(draft.id, rng, tz)
            )
        for appointment in appointments:
            inserted += _merge_if_new(
                session, AppointmentTable, appointment.id, _appointment_row(appointment, created_at)
            )
        change_id = 1
        for appointment_id, kind, at in persona_changes:
            row_key = f"chg_seed_{change_id:04d}"
            inserted += _merge_if_new(
                session,
                AppointmentChangeTable,
                row_key,
                AppointmentChangeTable(
                    id=row_key,
                    appointment_id=appointment_id,
                    kind=kind,
                    at=at,
                    by_conversation_id=None,
                    from_start_at=None,
                    to_start_at=None,
                ),
            )
            change_id += 1
        reminder_count = 0
        for appointment in appointments:
            if appointment.status is not AppointmentStatus.SCHEDULED:
                continue
            if appointment.start_at <= seed_now:
                continue
            reminder_count += 1
            inserted += _merge_if_new(
                session,
                ReminderTable,
                f"rem_{appointment.id}",
                ReminderTable(
                    id=f"rem_{appointment.id}",
                    appointment_id=appointment.id,
                    kind="t_minus_24h",
                    due_at=reminder_due_at(appointment.start_at),
                    status="pending",
                    attempts=0,
                ),
            )
        session.commit()
        counts = _counts(session)

    engine = _engine_of(session_factory)
    if reset or inserted > 0:
        HashChainedAuditLog(engine).append_sync(
            AuditEvent(
                ts=seed_now,
                actor_type="system",
                actor_id="seed",
                event="seed.loaded",
                details={"patients": counts["patients"], "appointments": counts["appointments"]},
            )
        )
    return SeedReport(
        branches=counts["branches"],
        practitioners=counts["practitioners"],
        services=counts["services"],
        patients=counts["patients"],
        minors=_minor_count(drafts),
        clinical_records=counts["clinical_records"],
        appointments=counts["appointments"],
        reminders=counts["reminders"],
        appointment_changes=counts["appointment_changes"],
        inserted_rows=inserted,
        reset=reset,
    )


def _merge_if_new(session: Session, table: Any, key: Any, row: Any) -> int:
    existing = session.get(table, key)
    session.merge(row)
    return 0 if existing is not None else 1


def _counts(session: Session) -> dict[str, int]:
    return {
        "branches": _count(session, BranchTable),
        "practitioners": _count(session, PractitionerTable),
        "services": _count(session, ServiceTable),
        "patients": _count(session, PatientTable),
        "clinical_records": _count(session, ClinicalRecordTable),
        "appointments": _count(session, AppointmentTable),
        "reminders": _count(session, ReminderTable),
        "appointment_changes": _count(session, AppointmentChangeTable),
    }


def _minor_count(drafts: Sequence[_PatientDraft]) -> int:
    reference = date(2026, 12, 1)
    return sum(1 for draft in drafts if age_on(draft.birth_date, reference) < _ADULT_AGE)


def _phone_for(patient_id: str) -> str:
    return f"+593 99 000 1{int(patient_id[1:]):03d}"


def _consent_at(rng: random.Random, tz: Any) -> datetime:
    start = date(2026, 1, 5)
    end = date(2026, 11, 14)
    day = start + timedelta(days=rng.randint(0, (end - start).days))
    return datetime.combine(day, time(rng.randint(9, 17), rng.randint(0, 59)), tzinfo=tz)


def _branch_row(branch: Branch, facts: ClinicFacts) -> BranchTable:
    return BranchTable(
        code=branch.code,
        name=branch.name,
        address=branch.address,
        phone=facts.contacts.phone,
        lat=branch.lat,
        lon=branch.lon,
        hours_json=json.dumps(
            {
                str(day): [opens.isoformat(), closes.isoformat()]
                for day, (opens, closes) in facts.opening_hours.by_weekday.items()
            },
            sort_keys=True,
        ),
    )


def _practitioner_row(practitioner: Practitioner) -> PractitionerTable:
    return PractitionerTable(
        id=practitioner.id,
        name=practitioner.name,
        specialty=practitioner.specialty,
        schedule_json=json.dumps(
            {str(day): branch for day, branch in sorted(practitioner.schedule.items())},
            sort_keys=True,
        ),
    )


def _service_row(service: Service) -> ServiceTable:
    return ServiceTable(
        code=service.code,
        name=service.name,
        duration_min=service.duration_min,
        price_usd=service.price_usd,
        practitioner_ids_json=json.dumps(list(service.practitioners)),
        notes=service.notes,
    )


def _appointment_row(appointment: _DraftAppointment, created_at: datetime) -> AppointmentTable:
    return AppointmentTable(
        id=appointment.id,
        patient_id=appointment.patient_id,
        practitioner_id=appointment.practitioner_id,
        branch_code=appointment.branch_code,
        service_code=appointment.service_code,
        start_at=appointment.start_at,
        end_at=appointment.start_at + timedelta(minutes=appointment.duration_min),
        status=appointment.status.value,
        created_via="seed",
        created_conversation_id=None,
        confirmed_at=None,
        created_at=created_at,
        updated_at=created_at,
    )


# --------------------------------------------------------------------------- demo users


def create_demo_users(
    session_factory: sessionmaker[Session],
    *,
    reset_users: bool = False,
    now: datetime | None = None,
) -> list[tuple[str, str, str]]:
    """Create ``recepcion``/``clinician``/``admin`` with random passwords (T5)."""
    created_at = now or datetime.now(UTC)
    created: list[tuple[str, str, str]] = []
    with session_factory() as session:
        if reset_users:
            for username in DEMO_USERS:
                row = session.scalar(select(UserTable).where(UserTable.username == username))
                if row is not None:
                    session.delete(row)
            session.flush()
        for username, role in _DEMO_USER_ROLES:
            existing = session.scalar(select(UserTable).where(UserTable.username == username))
            if existing is not None:
                continue
            import secrets  # noqa: PLC0415 - only random passwords, never persisted raw

            password = secrets.token_urlsafe(12)
            session.add(
                UserTable(
                    id=f"user_{username}",
                    username=username,
                    password_hash=hash_password(password),
                    role=role,
                    disabled=False,
                    created_at=created_at,
                )
            )
            created.append((username, role, password))
        session.commit()
    return created


# --------------------------------------------------------------------------- golden dataset


_SEED_TABLES: tuple[Any, ...] = (
    BranchTable,
    PractitionerTable,
    ServiceTable,
    PatientTable,
    ClinicalRecordTable,
    AppointmentTable,
    AppointmentChangeTable,
    ReminderTable,
)


def _json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def canonical_dataset(session_factory: sessionmaker[Session]) -> dict[str, list[dict[str, Any]]]:
    """Return a deterministic JSON-safe dump of every seeded table."""
    snapshot: dict[str, list[dict[str, Any]]] = {}
    with session_factory() as session:
        for table in _SEED_TABLES:
            primary_key = next(iter(table.__table__.primary_key.columns))
            rows = session.scalars(select(table).order_by(primary_key)).all()
            snapshot[table.__tablename__] = [
                {
                    column.name: _json_value(getattr(row, column.name))
                    for column in table.__table__.columns
                }
                for row in rows
            ]
    return snapshot


def dataset_digest(snapshot: Mapping[str, Any]) -> str:
    """Hash a canonical dataset dump with SHA-256 (golden test)."""
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def iter_seed_ids(session_factory: sessionmaker[Session]) -> Iterable[str]:
    """Return every seeded patient id (convenience for tests and tooling)."""
    with session_factory() as session:
        return list(session.scalars(select(PatientTable.id).order_by(PatientTable.id)))
