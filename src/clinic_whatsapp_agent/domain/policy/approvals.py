"""Human-readable descriptions for approval cards (D10/S20)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from clinic_whatsapp_agent.domain.models import Appointment

_MONTHS_ES = (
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

_GUAYAQUIL: tzinfo
try:  # pragma: no cover - exercised only on hosts without a tz database
    _GUAYAQUIL = ZoneInfo("America/Guayaquil")
except ZoneInfoNotFoundError:  # pragma: no cover
    _GUAYAQUIL = timezone(timedelta(hours=-5))

_VERBS = {
    "cancel_appointment": "Cancelar",
    "reschedule_appointment": "Reprogramar",
}
_DEFAULT_VERB = "Revisar"


def format_appointment_when(start_at: datetime) -> str:
    """Format an appointment instant as ``2 dic 10:00`` in clinic local time."""
    local = start_at.astimezone(_GUAYAQUIL)
    return f"{local.day} {_MONTHS_ES[local.month - 1]} {local:%H:%M}"


def describe_approval(
    tool: str,
    appointment: Appointment | None,
    *,
    service_name: str,
    practitioner_name: str,
) -> str:
    """Build the Spanish one-line action shown on an approval card (D10)."""
    verb = _VERBS.get(tool, _DEFAULT_VERB)
    if appointment is None:
        service = service_name or "servicio"
        practitioner = practitioner_name or "profesional"
        return f"{verb} una cita — {service} — {practitioner}"
    when = format_appointment_when(appointment.start_at)
    return f"{verb} cita del {when} — {service_name} — {practitioner_name}"


__all__ = ["describe_approval", "format_appointment_when"]
