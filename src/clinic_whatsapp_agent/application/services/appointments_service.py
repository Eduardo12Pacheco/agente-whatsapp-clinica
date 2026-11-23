"""Appointment use cases: slot search, booking, reschedule and cancel (S4-S8/D16).

The service owns the business sequence; the pure policy engine still authorizes
every call before it reaches this module, and the SQL repositories remain the
only persistence boundary.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from clinic_whatsapp_agent.application.dto import Reminder
from clinic_whatsapp_agent.application.facts import ClinicFacts
from clinic_whatsapp_agent.application.ports import (
    AppointmentRepository,
    ReminderRepository,
)
from clinic_whatsapp_agent.domain.booking_rules import BookingFacts, BookingRules
from clinic_whatsapp_agent.domain.errors import BookingRuleViolation, DenyCode
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    Patient,
    Slot,
)
from clinic_whatsapp_agent.domain.schedule import (
    Interval,
    generate_slots,
    parse_slot_id,
    pick_diverse,
    valid_slot,
)
from clinic_whatsapp_agent.domain.schedule import (
    slot_id as render_slot_id,
)

__all__ = [
    "AppointmentsService",
    "format_local_datetime",
    "format_local_time",
    "format_long_date",
    "slot_payload",
]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_REMINDER_KIND = "t_minus_24h"
_DEFAULT_RANGE_DAYS = 21
_MAX_RANGE_DAYS = 60
_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
_MONTHS_LONG = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def format_long_date(value: datetime) -> str:
    """Return ``miércoles 2 de diciembre`` for a clinic-local datetime."""
    return f"{_WEEKDAYS[value.weekday()]} {value.day} de {_MONTHS_LONG[value.month - 1]}"


def format_local_datetime(value: datetime) -> str:
    """Return ``miércoles 2 de diciembre, 10:00`` for a clinic-local datetime."""
    return f"{format_long_date(value)}, {value.strftime('%H:%M')}"


def format_local_time(value: datetime) -> str:
    """Return ``10:00`` for a clinic-local datetime."""
    return value.strftime("%H:%M")


def format_short_datetime(value: datetime) -> str:
    """Return ``2 dic 10:00`` used by approval cards."""
    return f"{value.day} {_MONTHS[value.month - 1]} {value.strftime('%H:%M')}"


def slot_payload(facts: ClinicFacts, slot: Slot) -> dict[str, object]:
    """Serialise a slot with the exact identifier the model must echo back."""
    start = slot.start_at
    end = start + timedelta(minutes=slot.duration_min)
    return {
        "slot_id": render_slot_id(slot),
        "label": format_local_datetime(start),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "practitioner": facts.practitioner(slot.practitioner_id).name,
        "branch": facts.branch(slot.branch_code).name,
    }


class AppointmentsService:
    """Slot generation and appointment lifecycle operations."""

    def __init__(
        self,
        facts: ClinicFacts,
        appointments: AppointmentRepository,
        reminders: ReminderRepository,
        *,
        reminder_lead_hours: int = 24,
    ) -> None:
        self._facts = facts
        self._appointments = appointments
        self._reminders = reminders
        self._lead_hours = reminder_lead_hours

    async def list_slots(  # noqa: PLR0913 - mirrors the tool arguments
        self,
        *,
        service_code: str,
        branch_code: str | None,
        date_from: date | None,
        date_to: date | None,
        practitioner_id: str | None,
        limit: int,
        now: datetime,
    ) -> list[Slot]:
        """Return diverse available slots consistent with the D16 schedule."""
        facts = self._facts
        day_from = date_from or now.astimezone(facts.tz).date()
        day_to = date_to or (day_from + timedelta(days=_DEFAULT_RANGE_DAYS))
        if (day_to - day_from).days + 1 > _MAX_RANGE_DAYS:
            day_to = day_from + timedelta(days=_MAX_RANGE_DAYS - 1)
        service = facts.service(service_code)
        local_now = now.astimezone(facts.tz)
        window = await self._appointments.list_week(
            day_from - timedelta(days=1), day_to + timedelta(days=1)
        )
        existing: dict[str, list[Interval]] = {}
        for appointment in window:
            if appointment.status is AppointmentStatus.CANCELLED:
                continue
            existing.setdefault(appointment.practitioner_id, []).append(
                Interval(
                    appointment.start_at,
                    appointment.start_at + timedelta(minutes=appointment.duration_min),
                )
            )
        slots: list[Slot] = []
        for practitioner in facts.practitioners:
            if practitioner_id is not None and practitioner.id != practitioner_id:
                continue
            if practitioner.id not in service.practitioners:
                continue
            slots.extend(
                generate_slots(
                    service,
                    practitioner,
                    facts.schedule,
                    existing.get(practitioner.id, []),
                    local_now,
                    day_from,
                    day_to,
                )
            )
        if branch_code is not None:
            slots = [slot for slot in slots if slot.branch_code == branch_code]
        return pick_diverse(sorted(slots, key=lambda item: item.start_at), limit)

    async def validate_slot(self, raw_slot_id: str, *, now: datetime) -> Slot | None:
        """Re-derive a slot's validity from the server-side schedule only."""
        facts = self._facts
        try:
            parsed = parse_slot_id(raw_slot_id)
            service = facts.service(parsed.service_code)
            practitioner = facts.practitioner(parsed.practitioner_id)
        except (KeyError, ValueError):
            return None
        start_at = parsed.start_at.replace(tzinfo=facts.tz)
        if facts.schedule.branch_for(practitioner.id, start_at.date()) != parsed.branch_code:
            return None
        existing = await self._appointments.overlapping(
            practitioner.id,
            start_at,
            start_at + timedelta(minutes=service.duration_min),
        )
        intervals = [
            Interval(
                appointment.start_at,
                appointment.start_at + timedelta(minutes=appointment.duration_min),
            )
            for appointment in existing
        ]
        if not valid_slot(
            service,
            practitioner,
            facts.schedule,
            intervals,
            now.astimezone(facts.tz),
            start_at,
        ):
            return None
        return Slot(
            practitioner_id=parsed.practitioner_id,
            branch_code=parsed.branch_code,
            service_code=parsed.service_code,
            start_at=start_at,
            duration_min=service.duration_min,
        )

    async def book(
        self,
        *,
        patient: Patient,
        raw_slot_id: str,
        conversation_id: str,
        now: datetime,
    ) -> Appointment:
        """Validate rules and create the appointment plus its reminder row."""
        slot = await self.validate_slot(raw_slot_id, now=now)
        if slot is None:
            raise BookingRuleViolation(DenyCode.SLOT_UNAVAILABLE)
        service = self._facts.service(slot.service_code)
        facts = await self.booking_facts(patient, slot)
        denial = BookingRules.check(patient, service, slot, facts)
        if denial is not None:
            raise BookingRuleViolation(denial)
        appointment = Appointment(
            id=new_id("appt", now, _ID_RNG),
            patient_id=patient.id,
            practitioner_id=slot.practitioner_id,
            branch_code=slot.branch_code,
            service_code=slot.service_code,
            start_at=slot.start_at,
            duration_min=service.duration_min,
            status=AppointmentStatus.SCHEDULED,
            created_via="whatsapp",
            created_conversation_id=conversation_id,
        )
        created = await self._appointments.add(appointment, now=now)
        await self._create_reminder(created, conversation_id)
        return created

    async def reschedule(
        self,
        *,
        patient: Patient,
        appointment_id: str,
        raw_slot_id: str,
        conversation_id: str,
        now: datetime,
    ) -> Appointment:
        """Move an owned appointment to a new valid slot and record the change."""
        appointment = await self._appointments.get(appointment_id)
        if appointment is None or appointment.patient_id != patient.id:
            raise BookingRuleViolation(DenyCode.APPOINTMENT_NOT_FOUND)
        slot = await self.validate_slot(raw_slot_id, now=now)
        if slot is None:
            raise BookingRuleViolation(DenyCode.SLOT_UNAVAILABLE)
        service = self._facts.service(slot.service_code)
        moved = await self._appointments.move(
            appointment_id,
            start_at=slot.start_at,
            duration_min=service.duration_min,
            now=now,
        )
        if moved is None:  # pragma: no cover - the row was read above
            raise BookingRuleViolation(DenyCode.APPOINTMENT_NOT_FOUND)
        await self._appointments.add_change(
            appointment_id,
            kind="reschedule",
            at=now,
            by_conversation_id=conversation_id,
            from_start_at=appointment.start_at,
            to_start_at=slot.start_at,
        )
        await self._refresh_reminder(moved, conversation_id)
        return moved

    async def cancel(
        self,
        *,
        appointment_id: str,
        conversation_id: str,
        now: datetime,
        reason: str | None = None,
    ) -> Appointment | None:
        """Cancel an authorized appointment and close its pending reminder."""
        appointment = await self._appointments.get(appointment_id)
        cancelled = await self._appointments.set_status(
            appointment_id, AppointmentStatus.CANCELLED, now=now
        )
        if cancelled is None:
            return None
        await self._appointments.add_change(
            appointment_id,
            kind="cancel",
            at=now,
            by_conversation_id=conversation_id,
            from_start_at=appointment.start_at if appointment is not None else None,
        )
        del reason  # P2 free text is stored by later approval flows, not in the change row
        await self._reminders.cancel_for_appointment(appointment_id, kind=_REMINDER_KIND)
        return cancelled

    async def confirm(self, appointment_id: str, *, now: datetime) -> Appointment | None:
        """Record the reminder confirmation timestamp."""
        return await self._appointments.confirm(appointment_id, at=now)

    async def booking_facts(self, patient: Patient, slot: Slot) -> BookingFacts:
        interval_end = slot.start_at + timedelta(minutes=slot.duration_min)
        others = await self._appointments.list_for_patient(
            patient.id, include_past=True, now=slot.start_at
        )
        overlapping = any(
            item.status is not AppointmentStatus.CANCELLED
            and item.start_at < interval_end
            and slot.start_at < item.start_at + timedelta(minutes=item.duration_min)
            for item in others
        )
        return BookingFacts(
            has_prior_consult=await self._appointments.has_service_history(
                patient.id, ["CON"], before=slot.start_at
            ),
            has_referral=patient.has_referral,
            has_orthodontic_history=await self._appointments.has_service_history(
                patient.id, ["ORV", "ORC"], before=slot.start_at
            ),
            guardian_on_file=bool(patient.guardian_name and patient.guardian_cedula),
            overlapping_appointment=overlapping,
            upcoming_count=await self._appointments.upcoming_count(patient.id, now=slot.start_at),
        )

    async def _create_reminder(self, appointment: Appointment, conversation_id: str) -> None:
        due_at = appointment.start_at - timedelta(hours=self._lead_hours)
        await self._reminders.create(
            Reminder(
                id=new_id("rem", appointment.start_at, _ID_RNG),
                appointment_id=appointment.id,
                kind=_REMINDER_KIND,
                due_at=due_at,
                status="pending",
                conversation_id=conversation_id,
            )
        )

    async def _refresh_reminder(self, appointment: Appointment, conversation_id: str) -> None:
        """Re-arm the unique reminder row with the new ``due_at`` (D23)."""
        existing = await self._reminders.get_for_appointment(appointment.id, kind=_REMINDER_KIND)
        if existing is None:
            await self._create_reminder(appointment, conversation_id)
            return
        if existing.status in {"pending", "sent", "replied", "expired", "skipped"}:
            await self._reminders.rearm_for_appointment(
                appointment.id,
                kind=_REMINDER_KIND,
                due_at=appointment.start_at - timedelta(hours=self._lead_hours),
                conversation_id=conversation_id,
            )
