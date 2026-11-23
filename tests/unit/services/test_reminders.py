"""Reminder rendering and lifecycle helpers (D23/S51-S54)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from clinic_whatsapp_agent.application.services.appointments_service import (
    format_long_date,
)
from clinic_whatsapp_agent.application.services.reminders_service import (
    render_reminder_text,
)
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.app_harness import AppHarness
from tests.support.builders import clinic_now


async def test_reminder_template_discloses_only_date_time_and_branch(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        appointments = await harness.container.deps.appointments.list_for_patient(
            "P0001", include_past=False, now=harness.clock.now()
        )
        appointment = appointments[0]
        text = render_reminder_text(
            appointment, branch_name="Urdesa", tz=harness.container.deps.facts.tz
        )
        assert text == (
            "Recordatorio de Clínica Dental Ceibo: tiene una cita el "
            "miércoles 2 de diciembre a las 10:00 en la sede Urdesa. "
            "Responda: 1) Confirmar  2) Reprogramar  3) Cancelar."
        )
        assert "Limpieza" not in text
        assert "Mendoza" not in text
        assert "María" not in text
        assert MSG.reminder_confirm == "Confirmar"
        assert MSG.reminder_reschedule == "Reprogramar"
        assert MSG.reminder_cancel == "Cancelar"
    finally:
        await harness.close()


async def test_reschedule_rearms_the_pending_reminder(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        appointments = await harness.container.deps.appointments.list_for_patient(
            "P0001", include_past=False, now=harness.clock.now()
        )
        appointment = appointments[0]
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        original_due = reminder.due_at

        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        slot = await harness.container.deps.appointments_service.validate_slot(
            "D01|URD|LIM|2026-12-04T11:00", now=harness.clock.now()
        )
        assert slot is not None
        moved = await harness.container.deps.appointments_service.reschedule(
            patient=patient,
            appointment_id=appointment.id,
            raw_slot_id="D01|URD|LIM|2026-12-04T11:00",
            conversation_id="conv_test",
            now=harness.clock.now(),
        )
        rearmed = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert rearmed is not None
        assert rearmed.status == "pending"
        assert rearmed.due_at == moved.start_at - timedelta(hours=24)
        assert rearmed.due_at != original_due
    finally:
        await harness.close()


async def test_cancellation_closes_the_pending_reminder(tmp_path: Path) -> None:
    harness = await AppHarness.create(tmp_path, now=clinic_now(hour=9))
    try:
        appointments = await harness.container.deps.appointments.list_for_patient(
            "P0001", include_past=False, now=harness.clock.now()
        )
        appointment = appointments[0]
        patient = await harness.container.deps.patients.get("P0001")
        assert patient is not None
        await harness.container.deps.appointments_service.cancel(
            appointment_id=appointment.id,
            conversation_id="conv_test",
            now=harness.clock.now(),
        )
        reminder = await harness.container.deps.reminders.get_for_appointment(
            appointment.id, kind="t_minus_24h"
        )
        assert reminder is not None
        assert reminder.status == "expired"
    finally:
        await harness.close()


@pytest.mark.parametrize(
    ("hour", "expected"),
    [
        (0, "miércoles 2 de diciembre"),
        (12, "miércoles 2 de diciembre"),
    ],
)
def test_format_long_date(hour: int, expected: str) -> None:
    value = clinic_now(day="2026-12-02", hour=hour)
    assert format_long_date(value) == expected
