"""Agenda, appointment, clinic catalog and policy-table routes (D24)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    appointment_payload,
    branch_payload,
    iso,
    practitioner_payload,
    service_payload,
)
from clinic_whatsapp_agent.domain.policy.describe import (
    approval_rule_rows,
    classification_rows,
    tool_catalog_rows,
)

__all__ = ["router"]

router = APIRouter(tags=["agenda"])
_any_role = require_roles(*ALL_ROLES)


def _parse_week(value: str | None, *, today: date) -> date:
    if not value:
        return today - timedelta(days=today.weekday())
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ApiError(400, "invalid_week", "La semana debe usar el formato YYYY-MM-DD.") from error
    return parsed - timedelta(days=parsed.weekday())


def _hours_label(hours: tuple[Any, Any] | None) -> str | None:
    if hours is None:
        return None
    return f"{hours[0].strftime('%H:%M')}-{hours[1].strftime('%H:%M')}"


@router.get("/agenda")
async def agenda(
    request: Request,
    week: str | None = Query(default=None),
    practitioner_id: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one Monday-Sunday agenda week with holidays and working days."""
    context = get_context(request)
    facts = context.container.deps.facts
    today = context.container.clock.local_now().date()
    start = _parse_week(week, today=today)
    end = start + timedelta(days=6)
    rows = await context.container.deps.appointments.list_week(start, end)
    if branch:
        rows = [item for item in rows if item.branch_code == branch]
    if practitioner_id:
        rows = [item for item in rows if item.practitioner_id == practitioner_id]
    patients = {}
    for appointment in rows:
        if appointment.patient_id not in patients:
            patients[appointment.patient_id] = await context.container.deps.patients.get(
                appointment.patient_id
            )
    appointments = []
    for item in rows:
        appointments.append(
            appointment_payload(
                item,
                patient=patients.get(item.patient_id),
                service=facts.service(item.service_code),
                practitioner=facts.practitioner(item.practitioner_id),
                branch=facts.branch(item.branch_code),
            )
        )
    days = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        clinic_hours = facts.schedule.hours_for(day)
        days.append(
            {
                "date": iso(day),
                "weekday": day.weekday(),
                "holiday": facts.holidays.is_holiday(day),
                "open": clinic_hours is not None,
                "hours": _hours_label(clinic_hours),
            }
        )
    holidays = [iso(item) for item in sorted(facts.holidays.dates) if start <= item <= end]
    working = [
        {
            "practitioner_id": practitioner.id,
            "weekday": day,
            "branch": branch_code,
        }
        for practitioner in facts.practitioners
        for day, branch_code in sorted(practitioner.schedule.items())
    ]
    return {
        "week_start": iso(start),
        "week_end": iso(end),
        "days": days,
        "appointments": appointments,
        "holidays": holidays,
        "working": working,
    }


@router.get("/appointments/{appointment_id}")
async def get_appointment(
    request: Request,
    appointment_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one appointment with patient name and conversation link."""
    context = get_context(request)
    appointment = await context.container.deps.appointments.get(appointment_id)
    if appointment is None:
        raise ApiError(404, "not_found", "No se encontró la cita.")
    patient = await context.container.deps.patients.get(appointment.patient_id)
    facts = context.container.deps.facts
    payload = appointment_payload(
        appointment,
        patient=patient,
        service=facts.service(appointment.service_code),
        practitioner=facts.practitioner(appointment.practitioner_id),
        branch=facts.branch(appointment.branch_code),
    )
    return payload


@router.get("/clinic")
async def clinic(request: Request, _auth: AuthenticatedUser = Depends(_any_role)) -> dict[str, Any]:
    """Return the public catalog: branches, practitioners and services."""
    context = get_context(request)
    facts = context.container.deps.facts
    return {
        "clinic": {
            "name": facts.clinic.name,
            "short_name": facts.clinic.short_name,
            "city": facts.clinic.city,
            "timezone": facts.clinic.timezone,
            "currency": facts.clinic.currency,
        },
        "contacts": {
            "whatsapp": facts.contacts.whatsapp,
            "phone": facts.contacts.phone,
            "emergency": facts.contacts.emergency,
            "email_citas": facts.contacts.email_citas,
            "email_privacidad": facts.contacts.email_privacidad,
            "website": facts.contacts.website,
        },
        "branches": [branch_payload(item) for item in facts.branches],
        "practitioners": [practitioner_payload(item) for item in facts.practitioners],
        "services": [service_payload(item) for item in facts.services],
    }


@router.get("/policy")
async def policy(_auth: AuthenticatedUser = Depends(_any_role)) -> dict[str, Any]:
    """Return the read-only policy tables shown in Ajustes."""
    return {
        "tools": tool_catalog_rows(),
        "approval_rules": approval_rule_rows(),
        "classification": classification_rows(),
    }
