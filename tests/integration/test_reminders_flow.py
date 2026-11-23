"""Reminder delivery, quick replies and policy-gated follow-ups (S51-S54/D23)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from clinic_whatsapp_agent.application.dto import Reminder
from clinic_whatsapp_agent.domain.models import Appointment, AppointmentStatus
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now

_VERIFY_SCRIPT = """\
script_id: reminder_cancel
entries:
  - call:
      tool: verify_identity
      args:
        cedula: "{{persona.P0001.cedula}}"
        birth_date: "{{persona.P0001.birth_date}}"
  - say: "Gracias, su identidad quedó verificada."
"""

_RESCHEDULE_SCRIPT = """\
script_id: reminder_reschedule
entries:
  - call:
      tool: find_available_slots
      args: {service_code: LIM, limit: 3}
  - say: >
      Claro, podemos reprogramar su cita. Estos son los horarios disponibles.
"""


def _script(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


async def _appointment(harness: AppHarness, patient_id: str = "P0001") -> Appointment:
    appointments = await harness.container.deps.appointments.list_for_patient(
        patient_id, include_past=False, now=harness.clock.now()
    )
    return appointments[0]


async def _run_reminders(harness: AppHarness) -> object:
    return await harness.container.reminders_service.run_due(now=harness.clock.now())


async def test_run_due_sends_once_after_the_due_instant_and_is_idempotent(
    tmp_path: Path,
) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        p0009_appointment = await _appointment(harness, "P0009")
        p0009_reminder = await harness.container.deps.reminders.get_for_appointment(
            p0009_appointment.id, kind="t_minus_24h"
        )
        assert p0009_reminder is not None

        first = await _run_reminders(harness)
        assert first.sent == 0  # type: ignore[attr-defined]
        p0009_after = await harness.container.deps.reminders.get(p0009_reminder.id)
        assert p0009_after is not None
        assert p0009_after.status == "skipped"
        assert p0009_after.skip_reason == "late"

        harness.clock.advance(timedelta(minutes=61))
        second = await _run_reminders(harness)
        assert second.sent == 1  # type: ignore[attr-defined]

        appointment = await _appointment(harness)
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "sent"

        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        conversation = await harness.container.deps.conversations.get_by_chat(
            "simulator", f"sim:{_digits(patient.phone)}"
        )
        assert conversation is not None
        assert conversation.open_reminder_id == reminder.id
        messages = await harness.container.deps.conversations.list_messages(conversation.id)
        assert messages[-1].body == (
            "Recordatorio de Clínica Dental Ceibo: tiene una cita el "
            "miércoles 2 de diciembre a las 10:00 en la sede Urdesa. "
            "Responda: 1) Confirmar  2) Reprogramar  3) Cancelar."
        )
        assert "Limpieza" not in messages[-1].body
        assert "Mendoza" not in messages[-1].body
        assert "María" not in messages[-1].body
        # T20: the simulator's history must be able to render the reminder chips.
        assert messages[-1].meta["quick_replies"] == list(MSG.reminder_quick_replies)

        third = await _run_reminders(harness)
        assert third.sent == 0  # type: ignore[attr-defined]
        assert "reminder.sent" in await harness.audit_events()
    finally:
        await harness.close()


async def test_confirm_reply_sets_confirmed_at_without_exposing_details(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        harness.clock.advance(timedelta(hours=1, minutes=1))
        await _run_reminders(harness)
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        appointment = await _appointment(harness)

        result = await harness.send("1", phone=patient.phone)
        assert MSG.confirm_done in result.replies[0].text
        assert "Limpieza" not in result.replies[0].text
        assert "10:00" not in result.replies[0].text
        refreshed = await harness.container.deps.appointments.get(appointment.id)
        assert refreshed is not None
        assert refreshed.confirmed_at is not None
        events = await harness.audit_events()
        assert "reminder.replied" in events
        assert "appointment.confirmed" in events

        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "replied"
        assert reminder.reply_action == "confirm"
    finally:
        await harness.close()


async def test_cancel_reply_asks_verification_then_goes_through_approval(
    tmp_path: Path,
) -> None:
    script = _script(tmp_path, "reminder_cancel", _VERIFY_SCRIPT)
    harness = await AppHarness.create(
        tmp_path,
        now=clinic_now(hour=9),
        fake_script_paths=[script],
        default_script="reminder_cancel",
    )
    try:
        harness.clock.advance(timedelta(hours=1, minutes=1))
        await _run_reminders(harness)
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        appointment = await _appointment(harness)

        first = await harness.send("3", phone=patient.phone)
        assert MSG.verify_request in first.replies[0].text
        conversation = await harness.container.deps.conversations.get(first.conversation_id)
        assert conversation is not None
        snapshot = await harness.container.graph.aget_state(
            {"configurable": {"thread_id": first.conversation_id}}
        )
        assert snapshot.values["pending_intent"] == {
            "action": "cancel",
            "appointment_id": appointment.id,
        }

        verification = await harness.send("Mi cédula es la de mi registro", phone=patient.phone)
        assert verification.approval is not None
        assert verification.status == "pending_approval"
        approved = await harness.container.approvals_service.approve(
            verification.approval.id,
            decided_by="recepcion1",  # type: ignore[union-attr]
        )
        assert approved.status == "bot"
        refreshed = await harness.container.deps.appointments.get(appointment.id)
        assert refreshed is not None
        assert refreshed.status is AppointmentStatus.CANCELLED
        events = await harness.audit_events()
        assert "reminder.replied" in events
        assert "approval.requested" in events
        assert "appointment.cancelled" in events
    finally:
        await harness.close()


async def test_reschedule_reply_continues_in_the_agent_flow(tmp_path: Path) -> None:
    script = _script(tmp_path, "reminder_reschedule", _RESCHEDULE_SCRIPT)
    harness = await AppHarness.create(
        tmp_path,
        now=clinic_now(hour=9),
        fake_script_paths=[script],
        default_script="reminder_reschedule",
    )
    try:
        harness.clock.advance(timedelta(hours=1, minutes=1))
        await _run_reminders(harness)
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        appointment = await _appointment(harness)

        result = await harness.send("2", phone=patient.phone)
        assert "Estos son los horarios disponibles" in result.replies[0].text
        refreshed = await harness.container.deps.appointments.get(appointment.id)
        assert refreshed is not None
        assert refreshed.status is AppointmentStatus.SCHEDULED
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "replied"
        assert reminder.reply_action == "reschedule"
    finally:
        await harness.close()


async def test_a_date_is_not_a_quick_reply(tmp_path: Path) -> None:
    script = _script(tmp_path, "reminder_reschedule", _RESCHEDULE_SCRIPT)
    harness = await AppHarness.create(
        tmp_path,
        now=clinic_now(hour=9),
        fake_script_paths=[script],
        default_script="reminder_reschedule",
    )
    try:
        harness.clock.advance(timedelta(hours=1, minutes=1))
        await _run_reminders(harness)
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        appointment = await _appointment(harness)

        result = await harness.send("1 de diciembre", phone=patient.phone)
        assert "Estos son los horarios disponibles" in result.replies[0].text
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "sent"
    finally:
        await harness.close()


async def test_opt_out_skips_the_reminder(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        await harness.container.deps.patients.update(replace(patient, reminder_opt_in=False))
        harness.clock.advance(timedelta(hours=1, minutes=1))
        result = await _run_reminders(harness)
        assert result.sent == 0  # type: ignore[attr-defined]
        appointment = await _appointment(harness)
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "skipped"
        assert reminder.skip_reason == "opted_out"
    finally:
        await harness.close()


async def test_cancelled_and_past_appointments_are_skipped(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        now = harness.clock.now()
        appointment = await _appointment(harness)
        await harness.container.deps.appointments.set_status(
            appointment.id, AppointmentStatus.CANCELLED, now=now
        )
        past = Appointment(
            id="appt_past_test",
            patient_id="P0001",
            practitioner_id="D01",
            branch_code="URD",
            service_code="LIM",
            start_at=now - timedelta(hours=1),
            duration_min=45,
            status=AppointmentStatus.SCHEDULED,
        )
        await harness.container.deps.appointments.add(past, now=now)
        await harness.container.deps.reminders.create(
            Reminder(
                id="rem_past_test",
                appointment_id=past.id,
                kind="t_minus_24h",
                due_at=now - timedelta(minutes=5),
            )
        )
        harness.clock.advance(timedelta(hours=1, minutes=1))
        await _run_reminders(harness)

        cancelled = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert cancelled is not None
        assert cancelled.status == "skipped"
        assert cancelled.skip_reason == "appointment_not_scheduled"
        past_reminder = await harness.container.deps.reminders.get("rem_past_test")
        assert past_reminder is not None
        assert past_reminder.status == "skipped"
        assert past_reminder.skip_reason == "appointment_past"
    finally:
        await harness.close()


def _digits(value: str) -> str:
    return "".join(character for character in value if character.isdigit())
