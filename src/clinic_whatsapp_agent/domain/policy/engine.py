"""Pure policy gate: decisions, sealed authorized calls and approval rules (D10)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Any, Literal

from pydantic import ValidationError

from clinic_whatsapp_agent.domain.cedula import validate_cedula
from clinic_whatsapp_agent.domain.errors import DenyCode
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    ApprovalRule,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.approvals import describe_approval
from clinic_whatsapp_agent.domain.policy.tools import (
    TOOL_CATALOG,
    BookAppointmentArgs,
    CancelAppointmentArgs,
    RegisterPatientArgs,
    ReportEmergencyArgs,
    RescheduleAppointmentArgs,
    ToolRisk,
    ToolSpec,
    VerifyIdentityArgs,
)

_APPROVAL_WINDOW = timedelta(hours=24)
_VERIFICATION_IDLE = timedelta(minutes=30)
_MAX_UPCOMING = 3
_BRUTEFORCE_LIMIT = 5
_LOCK_ALLOWED = frozenset(
    {
        "search_knowledge",
        "get_clinic_info",
        "list_services",
        "get_price",
        "find_available_slots",
        "request_human",
        "report_emergency",
    }
)
_FORBIDDEN_ARGS = frozenset({"patient_id", "consent", "consent_at"})
_IDENTITY_TOOLS_VOICE_DENIED = frozenset({"verify_identity", "register_patient"})

type Origin = Literal["llm", "system"]
type InputSource = Literal["text", "voice", "quick_reply"]


@dataclass(frozen=True, slots=True)
class RawToolCall:
    """A tool call as proposed by the model or the system before authorization."""

    name: str
    args: Mapping[str, Any]
    call_id: str = ""


@dataclass(frozen=True, slots=True)
class RegistrationState:
    """Consent/registration facts carried in a conversation."""

    consent_prompted: bool = False
    consent_confirmed: bool = False
    consent_at: datetime | None = None
    consent_text_version: str | None = None
    registered_patient_id: str | None = None


@dataclass(frozen=True, slots=True)
class SessionContext:
    """Session-scoped identity facts consumed by the gate (never persisted raw)."""

    conversation_id: str
    now: datetime
    verification: VerificationState = field(default_factory=VerificationState)
    locked: bool = False
    input_source: InputSource = "text"
    registration: RegistrationState = field(default_factory=RegistrationState)
    channel_phone: str | None = None


@dataclass(frozen=True, slots=True)
class PolicyFacts:
    """Facts loaded by the application layer before calling the pure engine."""

    appointment: Appointment | None = None
    changes_last_24h: int = 0
    slot_valid: bool | None = None
    prereq: bool | None = None
    age_allowed: bool | None = None
    patient_age: int | None = None
    existing_patient_by_cedula: bool = False
    requires_guardian: bool = False
    guardian_ok: bool = True
    patient_overlap: bool = False
    upcoming_count: int = 0
    attempt_counts: int = 0
    service_name: str = ""
    practitioner_name: str = ""
    synthetic_data: bool = True


class AuthorizedCall:
    """A call the engine has authorized; only the engine can construct it (S18)."""

    __slots__ = ("args", "call_id", "name", "patient_id")

    def __init__(
        self,
        token: object,
        *,
        name: str,
        args: Mapping[str, Any],
        call_id: str,
        patient_id: str | None,
    ) -> None:
        if token is not _TOKEN:
            raise TypeError("AuthorizedCall can only be created by PolicyEngine")
        self.name = name
        self.args: Mapping[str, Any] = MappingProxyType(dict(args))
        self.call_id = call_id
        self.patient_id = patient_id

    def __repr__(self) -> str:
        return f"AuthorizedCall(name={self.name!r}, call_id={self.call_id!r})"


@dataclass(frozen=True, slots=True)
class Allow:
    """The call may execute."""

    call: AuthorizedCall


@dataclass(frozen=True, slots=True)
class Deny:
    """The call is refused; ``code`` is the stable denial reason."""

    code: DenyCode
    detail: str = ""


@dataclass(frozen=True, slots=True)
class NeedsApproval:
    """The call must stop for a human approval first."""

    rule: ApprovalRule
    risk: ToolRisk
    human_description: str


type Decision = Allow | Deny | NeedsApproval

_TOKEN = object()


def _verified_patient_id(ctx: SessionContext) -> str | None:
    verification = ctx.verification
    if verification.status is not VerificationStatus.VERIFIED or verification.patient_id is None:
        return None
    last_activity = verification.last_activity_at
    if last_activity is not None and ctx.now - last_activity > _VERIFICATION_IDLE:
        return None
    return verification.patient_id


def _effective_patient_id(ctx: SessionContext) -> str | None:
    verified = _verified_patient_id(ctx)
    if verified is not None:
        return verified
    return ctx.registration.registered_patient_id


def _is_locked(ctx: SessionContext) -> bool:
    return ctx.locked or ctx.verification.status is VerificationStatus.LOCKED


def _appointment_denial(
    appointment: Appointment | None,
    expected_id: str,
    ctx: SessionContext,
) -> Deny | None:
    if (
        appointment is None
        or appointment.id != expected_id
        or appointment.status is not AppointmentStatus.SCHEDULED
    ):
        return Deny(DenyCode.APPOINTMENT_NOT_FOUND)
    patient_id = _effective_patient_id(ctx)
    if patient_id is None or appointment.patient_id != patient_id:
        return Deny(DenyCode.NOT_OWNER)
    if appointment.start_at <= ctx.now:
        return Deny(DenyCode.APPOINTMENT_IN_PAST)
    return None


def _identity_denial(
    parsed: VerifyIdentityArgs | RegisterPatientArgs, facts: PolicyFacts
) -> Deny | None:
    if not validate_cedula(parsed.cedula, synthetic_ok=facts.synthetic_data):
        return Deny(DenyCode.INVALID_CEDULA)
    return None


def _booking_denial(facts: PolicyFacts) -> Deny | None:
    if facts.slot_valid is False:
        return Deny(DenyCode.SLOT_UNAVAILABLE)
    if facts.prereq is False:
        return Deny(DenyCode.PREREQUISITE_MISSING)
    if facts.age_allowed is False:
        return Deny(DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE)
    if facts.patient_overlap:
        return Deny(DenyCode.PATIENT_OVERLAP)
    if facts.upcoming_count >= _MAX_UPCOMING:
        return Deny(DenyCode.MAX_UPCOMING)
    return None


def _register_denial(
    parsed: RegisterPatientArgs, ctx: SessionContext, facts: PolicyFacts
) -> Deny | None:
    registration = ctx.registration
    if not (registration.consent_confirmed and registration.consent_at is not None):
        return Deny(DenyCode.CONSENT_REQUIRED)
    identity = _identity_denial(parsed, facts)
    if identity is not None:
        return identity
    if facts.existing_patient_by_cedula:
        return Deny(DenyCode.ALREADY_REGISTERED)
    if facts.requires_guardian and not facts.guardian_ok:
        return Deny(DenyCode.GUARDIAN_REQUIRED)
    if facts.requires_guardian and not (parsed.guardian_name and parsed.guardian_cedula):
        return Deny(DenyCode.GUARDIAN_REQUIRED)
    return None


def _tool_specific_denial(  # noqa: PLR0911
    name: str, parsed: Any, ctx: SessionContext, facts: PolicyFacts
) -> Deny | None:
    if name == "verify_identity" and isinstance(parsed, VerifyIdentityArgs):
        identity = _identity_denial(parsed, facts)
        if identity is not None:
            return identity
        if facts.attempt_counts >= _BRUTEFORCE_LIMIT:
            return Deny(DenyCode.RATE_LIMITED)
        return None
    if name == "register_patient" and isinstance(parsed, RegisterPatientArgs):
        return _register_denial(parsed, ctx, facts)
    if name in {"cancel_appointment", "reschedule_appointment"}:
        expected_id = (
            parsed.appointment_id
            if isinstance(parsed, CancelAppointmentArgs | RescheduleAppointmentArgs)
            else ""
        )
        return _appointment_denial(facts.appointment, expected_id, ctx)
    if name == "book_appointment" and isinstance(parsed, BookAppointmentArgs):
        return _booking_denial(facts)
    if name == "report_emergency" and isinstance(parsed, ReportEmergencyArgs):
        return None
    return None


def _approval_decision(
    name: str,
    ctx: SessionContext,
    facts: PolicyFacts,
    approved_rules: frozenset[ApprovalRule],
) -> Decision | None:
    appointment = facts.appointment
    if appointment is None:
        return None
    starts_in = appointment.start_at - ctx.now
    if name == "cancel_appointment":
        if starts_in < _APPROVAL_WINDOW and ApprovalRule.CANCEL_LT_24H not in approved_rules:
            return NeedsApproval(
                ApprovalRule.CANCEL_LT_24H,
                ToolRisk.HIGH,
                describe_approval(
                    "cancel_appointment",
                    appointment,
                    service_name=facts.service_name,
                    practitioner_name=facts.practitioner_name,
                ),
            )
        return None
    if name == "reschedule_appointment":
        applicable: list[ApprovalRule] = []
        if facts.changes_last_24h >= 1:
            applicable.append(ApprovalRule.RESCHEDULE_SECOND_CHANGE_24H)
        if starts_in < _APPROVAL_WINDOW:
            applicable.append(ApprovalRule.RESCHEDULE_LT_24H)
        unapproved = [rule for rule in applicable if rule not in approved_rules]
        if unapproved:
            return NeedsApproval(
                unapproved[0],
                ToolRisk.HIGH,
                describe_approval(
                    "reschedule_appointment",
                    appointment,
                    service_name=facts.service_name,
                    practitioner_name=facts.practitioner_name,
                ),
            )
    return None


class PolicyEngine:
    """The single deterministic authorization point for every tool call (S18)."""

    @staticmethod
    def authorize(  # noqa: PLR0911
        call: RawToolCall,
        ctx: SessionContext,
        facts: PolicyFacts,
        *,
        origin: Origin = "llm",
        approved_rules: frozenset[ApprovalRule] = frozenset(),
    ) -> Decision:
        """Return Allow, Deny or NeedsApproval following the D10 rule chain."""
        spec = TOOL_CATALOG.get(call.name)
        if spec is None:
            return Deny(DenyCode.UNKNOWN_TOOL)
        if spec.system_only and origin == "llm":
            return Deny(DenyCode.SYSTEM_ONLY_TOOL)
        if any(key in spec.injected_args or key in _FORBIDDEN_ARGS for key in call.args):
            return Deny(DenyCode.FORBIDDEN_ARG)
        try:
            parsed = spec.arg_model.model_validate(dict(call.args))
        except ValidationError:
            return Deny(DenyCode.INVALID_ARGS)
        if _is_locked(ctx) and call.name not in _LOCK_ALLOWED:
            return Deny(DenyCode.LOCKED)
        if ctx.input_source == "voice" and call.name in _IDENTITY_TOOLS_VOICE_DENIED:
            return Deny(DenyCode.TEXT_REQUIRED_FOR_IDENTITY)
        denial = _verified_denial(spec, ctx)
        if denial is not None:
            return denial
        denial = _tool_specific_denial(call.name, parsed, ctx, facts)
        if denial is not None:
            return denial
        approval = _approval_decision(call.name, ctx, facts, approved_rules)
        if approval is not None:
            return approval
        return Allow(
            AuthorizedCall(
                _TOKEN,
                name=call.name,
                args=parsed.model_dump(),
                call_id=call.call_id,
                patient_id=_effective_patient_id(ctx),
            )
        )


def _verified_denial(spec: ToolSpec, ctx: SessionContext) -> Deny | None:
    if not spec.requires_verified:
        return None
    if _verified_patient_id(ctx) is not None:
        return None
    if spec.name == "book_appointment" and ctx.registration.registered_patient_id is not None:
        return None
    return Deny(DenyCode.NOT_VERIFIED)


__all__ = [
    "Allow",
    "AuthorizedCall",
    "Decision",
    "Deny",
    "NeedsApproval",
    "PolicyEngine",
    "PolicyFacts",
    "RawToolCall",
    "RegistrationState",
    "SessionContext",
]
