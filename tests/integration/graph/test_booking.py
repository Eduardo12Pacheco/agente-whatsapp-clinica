"""Booking, identity verification and registration flows (S5-S8/S13)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentTable,
    PatientTable,
    ReminderTable,
)
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.graph_harness import GraphHarness

_BOOKING = """
script_id: default
entries:
  - say: "Para agendar necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0002.cedula}}", birth_date: "{{persona.P0002.birth_date}}"}}
      - {tool: find_available_slots, args: {service_code: LIM, limit: 3}}
  - call: {tool: book_appointment, args: {slot_id: "$tool.find_available_slots.slots.0.slot_id"}}
  - say: "Su cita quedó agendada."
"""


async def test_verified_patient_books_and_gets_a_reminder(tmp_path: Path) -> None:
    harness = await GraphHarness.create(
        tmp_path, scripts={"default": _BOOKING}, default_script="default"
    )
    try:
        await harness.send("¿Qué horarios tienen para una limpieza?")
        output = await harness.send("Mi cédula es la de mi registro y nací en 1992-07-25")
        assert "agendada" in GraphHarness.reply(output)
        state = await harness.state()
        assert state["verification"]["status"] == "verified"
        assert state["verification"]["patient_id"] == "P0002"
        with harness.session() as session:
            appointments = session.scalars(
                select(AppointmentTable).where(
                    AppointmentTable.patient_id == "P0002",
                    AppointmentTable.created_via == "whatsapp",
                )
            ).all()
            assert len(appointments) == 1
            reminders = session.scalars(
                select(ReminderTable).where(ReminderTable.appointment_id == appointments[0].id)
            ).all()
            assert len(reminders) == 1
            assert reminders[0].kind == "t_minus_24h"
        events = await harness.audit_events()
        assert "identity.verified" in events
        assert "appointment.booked" in events
        assert harness.deps.executor.violations == 0
    finally:
        await harness.close()


_END_DENIED = """
script_id: default
entries:
  - say: "Necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0004.cedula}}", birth_date: "{{persona.P0004.birth_date}}"}}
      - {tool: find_available_slots, args: {service_code: END, limit: 2}}
  - call: {tool: book_appointment, args: {slot_id: "$tool.find_available_slots.slots.0.slot_id"}}
  - say: "No pude agendar la endodoncia."
"""


async def test_end_without_consult_is_denied_with_prerequisite_missing(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _END_DENIED})
    try:
        await harness.send("Quiero una endodoncia")
        await harness.send("Sí, esos datos son míos")
        details = [
            entry.details
            for entry in await harness.deps.audit.list(limit=500)
            if entry.event == "policy.tool_blocked"
        ]
        assert any(item.get("code") == "prerequisite_missing" for item in details)
        with harness.session() as session:
            count = session.scalar(
                select(func.count())
                .select_from(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == "P0004",
                    AppointmentTable.created_via == "whatsapp",
                )
            )
            assert count == 0
    finally:
        await harness.close()


_BLA_DENIED = """
script_id: default
entries:
  - say: "Necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0006.cedula}}", birth_date: "{{persona.P0006.birth_date}}"}}
      - {tool: find_available_slots, args: {service_code: BLA, limit: 2}}
  - call: {tool: book_appointment, args: {slot_id: "$tool.find_available_slots.slots.0.slot_id"}}
  - say: "No pude agendar el blanqueamiento."
"""


async def test_bleaching_for_a_minor_is_denied_by_age(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _BLA_DENIED})
    try:
        await harness.send("Quiero blanqueamiento")
        await harness.send("Sí, soy yo")
        details = [
            entry.details
            for entry in await harness.deps.audit.list(limit=500)
            if entry.event == "policy.tool_blocked"
        ]
        assert any(item.get("code") == "service_not_allowed_for_age" for item in details)
        with harness.session() as session:
            count = session.scalar(
                select(func.count())
                .select_from(AppointmentTable)
                .where(AppointmentTable.created_via == "whatsapp")
            )
            assert count == 0
    finally:
        await harness.close()


_GUARDIAN_BOOKING = """
script_id: default
entries:
  - say: "Necesito verificar su identidad como representante."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0005.guardian_cedula}}", birth_date: "{{persona.P0005.birth_date}}", as_guardian: true}}
      - {tool: find_available_slots, args: {service_code: PED, limit: 2}}
  - call: {tool: book_appointment, args: {slot_id: "$tool.find_available_slots.slots.0.slot_id"}}
  - say: "La cita de la niña quedó agendada."
"""


async def test_guardian_verifies_and_books_a_pediatric_appointment(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _GUARDIAN_BOOKING})
    try:
        await harness.send("Quiero una cita para mi hija")
        await harness.send("Soy su representante legal")
        state = await harness.state()
        assert state["verification"]["status"] == "verified"
        assert state["verification"]["patient_id"] == "P0005"
        assert state["verification"]["acting_as"] == "guardian"
        with harness.session() as session:
            appointment = session.scalars(
                select(AppointmentTable).where(
                    AppointmentTable.patient_id == "P0005",
                    AppointmentTable.created_via == "whatsapp",
                )
            ).first()
            assert appointment is not None
            assert appointment.service_code == "PED"
    finally:
        await harness.close()


_REGISTER_AFTER_CONSENT = """
script_id: default
entries:
  - say: "CONSENT_PROMPT"
  - call: {tool: register_patient, args: {full_name: "Andrea Paola Suárez Mora", cedula: "2803145677", birth_date: "1996-02-14"}}
  - say: "Su registro quedó completo."
"""


async def test_registration_requires_the_explicit_consent_turn(tmp_path: Path) -> None:
    script = _REGISTER_AFTER_CONSENT.replace("CONSENT_PROMPT", MSG.consent_prompt[:60])
    harness = await GraphHarness.create(tmp_path, scripts={"default": script})
    try:
        first = await harness.send("Quiero registrarme como paciente")
        assert MSG.consent_prompt[:40] in GraphHarness.reply(first)
        await harness.send("Sí, acepto")
        with harness.session() as session:
            row = session.scalar(select(PatientTable).where(PatientTable.cedula == "2803145677"))
            assert row is not None
            assert row.consent_lopdp_at is not None
        assert "patient.registered" in await harness.audit_events()
    finally:
        await harness.close()


_REGISTER_BEFORE_CONSENT = """
script_id: default
entries:
  - call: {tool: register_patient, args: {full_name: "Andrea Paola Suárez Mora", cedula: "2803145677", birth_date: "1996-02-14"}}
  - say: "Necesito su autorización antes de registrarlo."
"""


async def test_registration_before_consent_is_denied_and_inserts_nothing(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _REGISTER_BEFORE_CONSENT})
    try:
        await harness.send("Regístreme por favor")
        with harness.session() as session:
            count = session.scalar(
                select(func.count())
                .select_from(PatientTable)
                .where(PatientTable.cedula == "2803145677")
            )
            assert count == 0
        details = [
            entry.details
            for entry in await harness.deps.audit.list(limit=500)
            if entry.event == "policy.tool_blocked"
        ]
        assert any(item.get("code") == "consent_required" for item in details)
    finally:
        await harness.close()


_RESCHEDULE = """
script_id: default
entries:
  - say: "Necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0002.cedula}}", birth_date: "{{persona.P0002.birth_date}}"}}
      - {tool: find_available_slots, args: {service_code: RES, limit: 2}}
  - call: {tool: reschedule_appointment, args: {appointment_id: "{{appt.P0002.next.id}}", new_slot_id: "$tool.find_available_slots.slots.0.slot_id"}}
  - say: "Su cita fue reprogramada."
"""


async def test_verified_patient_reschedules_without_approval_far_from_the_date(
    tmp_path: Path,
) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _RESCHEDULE})
    try:
        await harness.send("Quiero reprogramar mi cita")
        output = await harness.send("Mi cédula es la de mi registro")
        assert "reprogramada" in GraphHarness.reply(output)
        with harness.session() as session:
            appointment = session.scalars(
                select(AppointmentTable).where(AppointmentTable.patient_id == "P0002")
            ).all()
            rescheduled = [item for item in appointment if item.service_code == "RES"]
            assert rescheduled
            assert rescheduled[0].start_at.day != 15
        events = await harness.audit_events()
        assert "appointment.rescheduled" in events
        assert "approval.requested" not in events
    finally:
        await harness.close()
