"""T5: deterministic synthetic dataset, appointments, reminders and golden hash."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.api.security import verify_password
from clinic_whatsapp_agent.adapters.persistence.seed import (
    SEED,
    canonical_dataset,
    create_demo_users,
    dataset_digest,
    load_new_patients,
    seed,
)
from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentChangeTable,
    AppointmentTable,
    AuditLogTable,
    BranchTable,
    ClinicalRecordTable,
    PatientTable,
    PractitionerTable,
    ReminderTable,
    ServiceTable,
    UserTable,
)
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.domain.booking_rules import BookingFacts, BookingRules
from clinic_whatsapp_agent.domain.cedula import validate_cedula
from clinic_whatsapp_agent.domain.models import AppointmentStatus, Patient, Slot, age_on
from clinic_whatsapp_agent.domain.schedule import Interval

REFERENCE = date(2026, 12, 1)
GOLDEN = Path(__file__).resolve().parents[2] / "tests" / "golden" / "seed.sha256"


def test_seed_counts_and_idempotence(seeded: tuple[object, sessionmaker[Session]]) -> None:
    _engine, session_factory = seeded
    first = seed(session_factory)
    second = seed(session_factory)
    assert first.format_counts() == second.format_counts()
    assert first.format_counts() == (
        "branches=2 practitioners=5 services=12 patients=60 minors=8 "
        "clinical_records=60 appointments=90 reminders=57 appointment_changes=1"
    )
    assert second.inserted_rows == 0
    digest = dataset_digest(canonical_dataset(session_factory))
    assert dataset_digest(canonical_dataset(session_factory)) == digest

    with session_factory() as session:
        audit_events = session.scalar(select(func.count()).select_from(AuditLogTable))
    assert audit_events == 1


def test_catalog_patients_and_clinical_records(
    seeded: tuple[object, sessionmaker[Session]],
) -> None:
    _engine, session_factory = seeded
    facts = load_clinic_facts()
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(BranchTable)) == 2
        assert session.scalar(select(func.count()).select_from(PractitionerTable)) == 5
        assert session.scalar(select(func.count()).select_from(ServiceTable)) == 12
        patients = list(session.scalars(select(PatientTable).order_by(PatientTable.id)).all())
        clinical = list(session.scalars(select(ClinicalRecordTable)).all())

    assert len(patients) == 60
    assert len(clinical) == 60
    assert len({patient.cedula for patient in patients}) == 60
    assert {patient.id for patient in patients} == {f"P{number:04d}" for number in range(1, 61)}
    for patient in patients:
        assert validate_cedula(patient.cedula, synthetic_ok=True)
        assert not validate_cedula(patient.cedula, synthetic_ok=False)
        assert patient.cedula[:2] == "28"
        number = int(patient.id[1:])
        assert patient.phone == f"+593 99 000 1{number:03d}"
        assert patient.email == f"{patient.email}"
        assert patient.email.endswith("@paciente.example")
        assert date(2026, 1, 5) <= patient.consent_lopdp_at.date() <= date(2026, 11, 14)
        assert patient.reminder_opt_in is True
    assert [patient.id for patient in patients if patient.has_referral] == ["P0011", "P0012"]

    minors = [patient for patient in patients if age_on(patient.birth_date, REFERENCE) < 18]
    assert len(minors) == 8
    for minor in minors:
        assert minor.guardian_name
        assert minor.guardian_cedula
        assert validate_cedula(minor.guardian_cedula, synthetic_ok=True)
    for record in clinical:
        assert "Alergia a la penicilina" in record.allergies
        assert "Plan: endodoncia pieza 36" in record.treatment_plan

    # The catalog is byte-for-byte the facts file.
    with session_factory() as session:
        branches = {row.code: row.name for row in session.scalars(select(BranchTable)).all()}
        services = {row.code: row for row in session.scalars(select(ServiceTable)).all()}
    assert branches == {branch.code: branch.name for branch in facts.branches}
    assert set(services) == {service.code for service in facts.services}
    for service in facts.services:
        row = services[service.code]
        assert row.name == service.name
        assert row.duration_min == service.duration_min
        assert float(row.price_usd) == float(service.price_usd)


def _assert_no_overlaps(appointments: list[AppointmentTable]) -> None:
    busy: dict[str, list[Interval]] = {}
    for appointment in appointments:
        start_at = appointment.start_at
        end_at = start_at + timedelta(minutes=(appointment.end_at - start_at).seconds // 60)
        for key in (f"p:{appointment.practitioner_id}", f"x:{appointment.patient_id}"):
            interval = Interval(start_at, end_at)
            assert not any(interval.overlaps(other) for other in busy.get(key, [])), key
            busy.setdefault(key, []).append(interval)


def test_appointments_follow_schedule_and_statuses(
    seeded: tuple[object, sessionmaker[Session]],
) -> None:
    _engine, session_factory = seeded
    facts = load_clinic_facts()
    with session_factory() as session:
        appointments = list(
            session.scalars(select(AppointmentTable).order_by(AppointmentTable.start_at)).all()
        )
    assert len(appointments) == 90
    first_day = date(2026, 11, 15)
    last_day = date(2026, 12, 31)
    for appointment in appointments:
        local = appointment.start_at.astimezone(facts.tz)
        local_end = appointment.end_at.astimezone(facts.tz)
        assert first_day <= local.date() <= last_day
        assert local.minute % 15 == 0
        assert local.second == 0
        assert facts.schedule.branch_for(appointment.practitioner_id, local.date()) == (
            appointment.branch_code
        )
        hours = facts.schedule.hours_for(local.date())
        assert hours is not None
        assert hours[0] <= local.time()
        assert local_end.time() <= hours[1] or local_end.date() > local.date()
        assert not facts.holidays.is_holiday(local.date())
        service = facts.service(appointment.service_code)
        assert (local_end - local) == timedelta(minutes=service.duration_min)

    _assert_no_overlaps(appointments)

    now = datetime(2026, 12, 1, 9, 0, tzinfo=facts.tz)
    past = [item for item in appointments if item.start_at < now]
    future = [item for item in appointments if item.start_at >= now]
    assert {item.status for item in past} <= {"completed", "cancelled", "no_show"}
    assert {item.status for item in future} <= {"scheduled", "cancelled"}
    completed = sum(1 for item in past if item.status == "completed")
    scheduled = sum(1 for item in future if item.status == "scheduled")
    assert completed / len(past) >= 0.6
    assert scheduled / len(future) >= 0.8


def _persona_appointments(session_factory: sessionmaker[Session], patient_id: str) -> list[str]:
    with session_factory() as session:
        rows = session.scalars(
            select(AppointmentTable)
            .where(AppointmentTable.patient_id == patient_id)
            .order_by(AppointmentTable.start_at)
        ).all()
    facts = load_clinic_facts()
    return [
        f"{row.service_code} {row.practitioner_id} {row.branch_code} "
        f"{row.start_at.astimezone(facts.tz).strftime('%Y-%m-%dT%H:%M')} {row.status}"
        for row in rows
    ]


def test_fixed_demo_personas(seeded: tuple[object, sessionmaker[Session]]) -> None:
    _engine, session_factory = seeded
    facts = load_clinic_facts()
    assert _persona_appointments(session_factory, "P0001") == [
        "LIM D01 URD 2026-12-02T10:00 scheduled",
        "CON D01 URD 2026-12-15T11:00 scheduled",
    ]
    assert _persona_appointments(session_factory, "P0002") == [
        "CON D01 URD 2026-11-18T09:00 completed",
        "RES D01 URD 2026-12-15T09:00 scheduled",
    ]
    assert _persona_appointments(session_factory, "P0003") == [
        "ORV D03 SAM 2026-11-19T16:00 completed",
        "ORC D03 SAM 2026-12-08T16:00 scheduled",
    ]
    assert _persona_appointments(session_factory, "P0004") == [
        "LIM D01 URD 2026-11-20T09:00 completed"
    ]
    assert _persona_appointments(session_factory, "P0005") == [
        "PED D04 URD 2026-12-08T10:00 scheduled"
    ]
    assert _persona_appointments(session_factory, "P0006") == [
        "CON D01 URD 2026-12-10T11:00 scheduled"
    ]
    assert _persona_appointments(session_factory, "P0007") == [
        "LIM D01 URD 2026-12-03T09:00 scheduled",
        "RES D01 URD 2026-12-04T10:00 scheduled",
        "CON D04 URD 2026-12-05T11:00 scheduled",
    ]
    assert _persona_appointments(session_factory, "P0008") == [
        "RES D01 URD 2026-12-09T14:00 scheduled"
    ]
    assert _persona_appointments(session_factory, "P0009") == [
        "EXT D01 URD 2026-12-01T17:00 scheduled"
    ]

    with session_factory() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == "P0004",
                    AppointmentTable.service_code == "CON",
                )
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == "P0007",
                    AppointmentTable.status == "scheduled",
                    AppointmentTable.start_at >= datetime(2026, 12, 1, 14, 0, tzinfo=facts.tz),
                )
            )
            == 3
        )
        change = session.scalar(select(AppointmentChangeTable))
        assert change is not None
        assert change.kind == "reschedule"
        assert change.at.astimezone(facts.tz).strftime("%Y-%m-%dT%H:%M") == "2026-12-01T08:00"

        p0005 = session.get(PatientTable, "P0005")
        p0006 = session.get(PatientTable, "P0006")
        assert age_on(p0005.birth_date, REFERENCE) == 9
        assert age_on(p0006.birth_date, REFERENCE) == 15


def test_appointments_pass_booking_rules(
    seeded: tuple[object, sessionmaker[Session]],
) -> None:
    _engine, session_factory = seeded
    facts = load_clinic_facts()
    demo_now = datetime(2026, 12, 1, 9, 0, tzinfo=facts.tz)
    with session_factory() as session:
        patients = {row.id: row for row in session.scalars(select(PatientTable)).all()}
        appointments = list(
            session.scalars(select(AppointmentTable).order_by(AppointmentTable.start_at)).all()
        )
    history: dict[str, list[AppointmentTable]] = {}
    for appointment in appointments:
        patient_row = patients[appointment.patient_id]
        clinical_facts = BookingFacts(
            has_prior_consult=any(
                prior.service_code == "CON" and prior.status in {"scheduled", "completed"}
                for prior in history.get(appointment.patient_id, [])
            ),
            has_referral=patient_row.has_referral,
            has_orthodontic_history=any(
                prior.service_code in {"ORV", "ORC"} and prior.status in {"scheduled", "completed"}
                for prior in history.get(appointment.patient_id, [])
            ),
            guardian_on_file=bool(patient_row.guardian_name),
            overlapping_appointment=False,
            upcoming_count=sum(
                1
                for prior in history.get(appointment.patient_id, [])
                if prior.status == "scheduled" and prior.start_at >= demo_now
            ),
        )
        patient = _patient_from_row(patient_row)
        slot = Slot(
            practitioner_id=appointment.practitioner_id,
            branch_code=appointment.branch_code,
            service_code=appointment.service_code,
            start_at=appointment.start_at.astimezone(facts.tz),
            duration_min=(appointment.end_at - appointment.start_at).seconds // 60,
        )
        denial = BookingRules.check(
            patient, facts.service(appointment.service_code), slot, clinical_facts
        )
        assert denial is None, (appointment.id, denial)
        history.setdefault(appointment.patient_id, []).append(appointment)


def _patient_from_row(row: PatientTable) -> Patient:
    return Patient(
        id=row.id,
        full_name=row.full_name,
        cedula=row.cedula,
        birth_date=row.birth_date,
        sex=row.sex,
        phone=row.phone or "",
        email=row.email or "",
        preferred_branch=row.preferred_branch,
        insurer=row.insurer,
        guardian_name=row.guardian_name,
        guardian_cedula=row.guardian_cedula,
        consent_lopdp_at=row.consent_lopdp_at,
        reminder_opt_in=row.reminder_opt_in,
        has_referral=row.has_referral,
    )


def test_reminders_for_future_scheduled_appointments(
    seeded: tuple[object, sessionmaker[Session]],
) -> None:
    _engine, session_factory = seeded
    with session_factory() as session:
        appointments = session.scalars(select(AppointmentTable)).all()
        reminders = {
            row.appointment_id: row for row in session.scalars(select(ReminderTable)).all()
        }
    expected = {
        appointment.id
        for appointment in appointments
        if appointment.status == AppointmentStatus.SCHEDULED.value
        and appointment.start_at > datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    }
    assert set(reminders) == expected
    assert len(reminders) == 57
    for appointment in appointments:
        reminder = reminders.get(appointment.id)
        if reminder is None:
            continue
        assert reminder.kind == "t_minus_24h"
        assert reminder.status == "pending"
        assert reminder.due_at == appointment.start_at - timedelta(hours=24)


def test_new_patient_personas() -> None:
    patients = load_new_patients()
    assert len(patients) == 2
    for patient in patients:
        assert validate_cedula(patient.cedula, synthetic_ok=True)
        assert patient.cedula[:2] == "28"
    minor = patients[1]
    assert age_on(minor.birth_date, REFERENCE) < 14
    assert minor.guardian_name


def test_demo_users(seeded: tuple[object, sessionmaker[Session]]) -> None:
    _engine, session_factory = seeded
    created = create_demo_users(session_factory)
    assert [username for username, _role, _password in created] == [
        "recepcion",
        "clinician",
        "admin",
    ]
    assert {role for _username, role, _password in created} == {"recepcion", "clinician", "admin"}
    with session_factory() as session:
        for username, _role, password in created:
            row = session.scalar(select(UserTable).where(UserTable.username == username))
            assert row is not None
            assert verify_password(password, row.password_hash)
    assert create_demo_users(session_factory) == []
    recreated = create_demo_users(session_factory, reset_users=True)
    assert len(recreated) == 3


def test_seed_reset_reloads_without_touching_audit(
    seeded: tuple[object, sessionmaker[Session]],
) -> None:
    _engine, session_factory = seeded
    with session_factory() as session:
        before = session.scalar(select(func.count()).select_from(PatientTable))
    report = seed(session_factory, reset=True)
    assert report.reset is True
    assert report.patients == before == 60


def test_golden_dataset(seeded: tuple[object, sessionmaker[Session]]) -> None:
    _engine, session_factory = seeded
    digest = dataset_digest(canonical_dataset(session_factory))
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(f"{digest}\n", encoding="utf-8")
    assert GOLDEN.exists(), "run with UPDATE_GOLDEN=1 to create tests/golden/seed.sha256"
    assert GOLDEN.read_text(encoding="utf-8").strip() == digest


@pytest.mark.parametrize("seed_value", [SEED])
def test_seed_constant(seed_value: int) -> None:
    assert seed_value == 20261122
