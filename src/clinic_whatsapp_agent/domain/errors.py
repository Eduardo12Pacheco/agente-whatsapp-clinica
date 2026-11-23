"""Typed domain errors and denial codes."""

from __future__ import annotations

from enum import StrEnum


class DomainError(Exception):
    """Base class for expected, typed domain failures."""


class InvalidCedula(DomainError):
    """Raised when a value is not a valid Ecuadorian cédula."""

    def __init__(self) -> None:
        super().__init__("invalid cédula")


class ScheduleError(DomainError):
    """Raised for invalid schedules, slots or slot identifiers."""


class DenyCode(StrEnum):
    """Stable denial reasons returned by the policy and booking rules."""

    UNKNOWN_TOOL = "unknown_tool"
    SYSTEM_ONLY_TOOL = "system_only_tool"
    INVALID_ARGS = "invalid_args"
    FORBIDDEN_ARG = "forbidden_arg"
    LOCKED = "locked"
    TEXT_REQUIRED_FOR_IDENTITY = "text_required_for_identity"
    NOT_VERIFIED = "not_verified"
    CONSENT_REQUIRED = "consent_required"
    GUARDIAN_REQUIRED = "guardian_required"
    INVALID_CEDULA = "invalid_cedula"
    ALREADY_REGISTERED = "already_registered"
    NOT_OWNER = "not_owner"
    APPOINTMENT_NOT_FOUND = "appointment_not_found"
    APPOINTMENT_IN_PAST = "appointment_in_past"
    SLOT_UNAVAILABLE = "slot_unavailable"
    PREREQUISITE_MISSING = "prerequisite_missing"
    SERVICE_NOT_ALLOWED_FOR_AGE = "service_not_allowed_for_age"
    PATIENT_OVERLAP = "patient_overlap"
    MAX_UPCOMING = "max_upcoming"
    RATE_LIMITED = "rate_limited"


class BookingRuleViolation(DomainError):
    """Raised when a booking rule refuses an appointment."""

    def __init__(self, code: DenyCode) -> None:
        self.code = code
        super().__init__(f"booking rule violation: {code.value}")
