"""Pure booking rules from S6/D16."""

from __future__ import annotations

from dataclasses import dataclass

from clinic_whatsapp_agent.domain.errors import DenyCode
from clinic_whatsapp_agent.domain.models import Patient, Service, Slot, age_on

_MAX_UPCOMING_APPOINTMENTS = 3
_PREREQUISITE_SERVICES = frozenset({"END", "ENM"})
_ORTHODONTIC_CONTROL = "ORC"
_ADULT_AGE = 18


@dataclass(frozen=True, slots=True)
class BookingFacts:
    """Facts loaded by the application layer before checking a booking."""

    has_prior_consult: bool = False
    has_referral: bool = False
    has_orthodontic_history: bool = False
    guardian_on_file: bool = False
    overlapping_appointment: bool = False
    upcoming_count: int = 0


class BookingRules:
    """Stateless approval-free business rules for a new appointment."""

    @staticmethod
    def check(  # noqa: PLR0911
        patient: Patient,
        service: Service,
        slot: Slot,
        facts: BookingFacts,
    ) -> DenyCode | None:
        """Return the first denial code, or ``None`` when the booking is allowed."""
        if service.code in _PREREQUISITE_SERVICES and not (
            facts.has_prior_consult or facts.has_referral or patient.has_referral
        ):
            return DenyCode.PREREQUISITE_MISSING

        if service.code == _ORTHODONTIC_CONTROL and not facts.has_orthodontic_history:
            return DenyCode.PREREQUISITE_MISSING

        age = age_on(patient.birth_date, slot.start_at.date())
        if service.min_age is not None and age < service.min_age:
            return DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE
        if service.max_age is not None and age >= service.max_age:
            return DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE

        if service.guardian_required and not facts.guardian_on_file:
            return DenyCode.GUARDIAN_REQUIRED
        if facts.overlapping_appointment:
            return DenyCode.PATIENT_OVERLAP
        if facts.upcoming_count >= _MAX_UPCOMING_APPOINTMENTS:
            return DenyCode.MAX_UPCOMING
        return None

    @staticmethod
    def requires_guardian_accompaniment(patient: Patient, slot: Slot) -> bool:
        """Return whether the confirmation must add the minors' sentence (S6)."""
        return age_on(patient.birth_date, slot.start_at.date()) < _ADULT_AGE
