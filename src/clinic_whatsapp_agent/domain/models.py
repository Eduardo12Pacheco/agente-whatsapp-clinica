"""Pure domain entities and value objects (no I/O, no framework imports)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from clinic_whatsapp_agent.domain.errors import DenyCode

__all__ = [
    "ActingAs",
    "Appointment",
    "AppointmentStatus",
    "ApprovalRule",
    "Branch",
    "ConversationStatus",
    "DenyCode",
    "Patient",
    "Practitioner",
    "Service",
    "Slot",
    "VerificationState",
    "VerificationStatus",
    "age_on",
]


class AppointmentStatus(StrEnum):
    """Lifecycle of an appointment."""

    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class ConversationStatus(StrEnum):
    """Ownership/lifecycle of a patient conversation."""

    BOT = "bot"
    HUMAN = "human"
    PENDING_APPROVAL = "pending_approval"
    LOCKED = "locked"
    CLOSED = "closed"


class VerificationStatus(StrEnum):
    """Identity-verification status of a conversation."""

    ANONYMOUS = "anonymous"
    VERIFIED = "verified"
    LOCKED = "locked"


class ActingAs(StrEnum):
    """Whether the verified person is the patient or their legal guardian."""

    SELF = "self"
    GUARDIAN = "guardian"


class ApprovalRule(StrEnum):
    """Named human-approval rules from the tool catalog."""

    CANCEL_LT_24H = "cancel_lt_24h"
    RESCHEDULE_LT_24H = "reschedule_lt_24h"
    RESCHEDULE_SECOND_CHANGE_24H = "reschedule_second_change_24h"


@dataclass(frozen=True, slots=True)
class Branch:
    """A physical clinic branch."""

    code: str
    name: str
    address: str
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class Practitioner:
    """A fictional practitioner and their weekly branch assignment."""

    id: str
    name: str
    specialty: str
    schedule: Mapping[int, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Service:
    """A catalog service with its duration, price and machine rules."""

    code: str
    name: str
    duration_min: int
    price_usd: Decimal
    practitioners: tuple[str, ...]
    notes: str = ""
    requires_prior: tuple[str, ...] = ()
    min_age: int | None = None
    max_age: int | None = None
    guardian_required: bool = False
    only_existing_orthodontic: bool = False


@dataclass(frozen=True, slots=True)
class Patient:
    """A synthetic patient record (P1/P2 fields only; clinical data lives apart)."""

    id: str
    full_name: str
    cedula: str
    birth_date: date
    sex: str
    phone: str
    email: str
    preferred_branch: str
    insurer: str | None = None
    guardian_name: str | None = None
    guardian_cedula: str | None = None
    consent_lopdp_at: datetime | None = None
    reminder_opt_in: bool = True
    has_referral: bool = False


@dataclass(frozen=True, slots=True)
class Slot:
    """A concrete point in the schedule for one practitioner/service/branch."""

    practitioner_id: str
    branch_code: str
    service_code: str
    start_at: datetime
    duration_min: int


@dataclass(frozen=True, slots=True)
class Appointment:
    """A booked appointment."""

    id: str
    patient_id: str
    practitioner_id: str
    branch_code: str
    service_code: str
    start_at: datetime
    duration_min: int
    status: AppointmentStatus = AppointmentStatus.SCHEDULED
    created_at: datetime | None = None
    confirmed_at: datetime | None = None
    created_via: str | None = None
    created_conversation_id: str | None = None


@dataclass(frozen=True, slots=True)
class VerificationState:
    """Identity state carried in a conversation (D11)."""

    status: VerificationStatus = VerificationStatus.ANONYMOUS
    patient_id: str | None = None
    acting_as: ActingAs | None = None
    guardian_cedula: str | None = None
    verified_at: datetime | None = None
    last_activity_at: datetime | None = None
    failed_attempts: int = 0
    locked_until: datetime | None = None

    @classmethod
    def anonymous(cls) -> VerificationState:
        """Return the initial anonymous state."""
        return cls()


def age_on(birth_date: date, on_date: date) -> int:
    """Return the completed age on ``on_date``."""
    return (
        on_date.year
        - birth_date.year
        - ((on_date.month, on_date.day) < (birth_date.month, birth_date.day))
    )
