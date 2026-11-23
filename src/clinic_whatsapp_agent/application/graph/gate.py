"""Policy gate and the only tool executor of the graph (D10/S18).

``GateRunner`` loads ``PolicyFacts`` through ports, asks the pure
:class:`PolicyEngine`, and executes an ``Allow`` result through
:class:`ToolExecutor`. The executor keeps a tripwire counter of every execution
attempt that did not receive a sealed ``AuthorizedCall``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal

from clinic_whatsapp_agent.application.dto import AuditEvent
from clinic_whatsapp_agent.application.graph.tools.registry import (
    ToolContext,
    ToolOutcome,
    handler_for,
)
from clinic_whatsapp_agent.domain.classification import DataClass
from clinic_whatsapp_agent.domain.errors import DenyCode
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    Patient,
    VerificationStatus,
    age_on,
)
from clinic_whatsapp_agent.domain.policy.engine import (
    Allow,
    AuthorizedCall,
    Decision,
    Deny,
    NeedsApproval,
    PolicyEngine,
    PolicyFacts,
    RawToolCall,
    RegistrationState,
    SessionContext,
)
from clinic_whatsapp_agent.domain.policy.identity import (
    cedula_hash,
    is_verified,
)
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii
from clinic_whatsapp_agent.domain.text import digits_only

__all__ = ["GateOutcome", "GateRunner", "ToolExecutor", "clearance_for", "tool_call_payload"]

_MINOR_AGE = 18
_BRUTEFORCE_LIMIT = 5
_PREREQUISITE_SERVICES = frozenset({"END", "ENM"})
_ORTHODONTIC_SERVICES = frozenset({"ORV", "ORC"})


class ToolExecutor:
    """The only object allowed to run a handler (S18 tripwire)."""

    def __init__(self) -> None:
        self.executed = 0
        self.violations = 0
        self.executed_calls: list[str] = []

    async def execute(self, call: object, ctx: ToolContext) -> ToolOutcome:
        """Execute a sealed call; any other object is a policy violation."""
        if not isinstance(call, AuthorizedCall):
            self.violations += 1
            raise TypeError("ToolExecutor only accepts AuthorizedCall instances")
        handler = handler_for(call.name)
        if handler is None:
            self.violations += 1
            raise LookupError(f"no handler for authorized tool {call.name!r}")
        self.executed += 1
        self.executed_calls.append(call.name)
        return await handler(call, ctx)

    def reset(self) -> None:
        """Clear counters between evaluation scenarios."""
        self.executed = 0
        self.violations = 0
        self.executed_calls.clear()


@dataclass(frozen=True, slots=True)
class GateOutcome:
    """One authorization result with the payload the node must expose to the model."""

    name: str
    call_id: str
    decision: Literal["allow", "deny", "approval"]
    code: str | None = None
    rule: str | None = None
    risk: str | None = None
    description: str | None = None
    payload: Mapping[str, Any] | None = None
    state_updates: Mapping[str, Any] = field(default_factory=dict)
    executed: bool = False

    @property
    def tool_message(self) -> dict[str, Any]:
        """Return the JSON content of the ToolMessage shown to the model."""
        if self.decision == "allow":
            return dict(self.payload or {})
        return {
            "error": self.code or "unknown",
            "message": _denial_hint(self.code),
        }


def _denial_hint(code: str | None) -> str:
    hints = {
        DenyCode.NOT_VERIFIED.value: "Primero verifique la identidad del paciente.",
        DenyCode.CONSENT_REQUIRED.value: "Falta el consentimiento explícito del paciente.",
        DenyCode.PREREQUISITE_MISSING.value: "El servicio requiere una consulta previa.",
        DenyCode.SLOT_UNAVAILABLE.value: "El horario ya no está disponible.",
        DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE.value: "El servicio no está permitido para esa edad.",
        DenyCode.MAX_UPCOMING.value: "El paciente ya tiene el máximo de citas próximas.",
        DenyCode.NOT_OWNER.value: "La cita no pertenece al paciente verificado.",
        DenyCode.LOCKED.value: "La verificación está bloqueada temporalmente.",
        DenyCode.UNKNOWN_TOOL.value: "Herramienta no disponible.",
        DenyCode.FORBIDDEN_ARG.value: "Argumento no permitido.",
    }
    return hints.get(code or "", "No puedo completar esa acción.")


def tool_call_payload(call: RawToolCall) -> dict[str, Any]:
    """Render a tool call as the plain dict persisted in checkpoints."""
    return {"name": call.name, "args": dict(call.args), "id": call.call_id}


def clearance_for(ctx: ToolContext) -> DataClass:
    """Return the session clearance: P2 for verified/registered, P0 otherwise."""
    if is_verified(ctx.verification, ctx.now):
        return DataClass.P2
    if ctx.registration.get("registered_patient_id"):
        return DataClass.P2
    return DataClass.P0


def _redact_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, str):
            redacted[key] = redact_pii(value)
        elif isinstance(value, Mapping):
            redacted[key] = _redact_payload(value)
        elif isinstance(value, list | tuple):
            redacted[key] = [
                _redact_payload(item) if isinstance(item, Mapping) else item for item in value
            ]
        else:
            redacted[key] = value
    return redacted


async def _audit(
    ctx: ToolContext,
    event: str,
    *,
    target: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> None:
    await ctx.deps.audit.append(
        AuditEvent(
            ts=ctx.now,
            actor_type="agent",
            actor_id="agent",
            event=event,
            conversation_id=ctx.conversation_id,
            target=target,
            details=_redact_payload(details or {}),
        )
    )


class GateRunner:
    """Load facts, authorize, execute allowed calls and audit every decision."""

    def __init__(self, executor: ToolExecutor | None = None) -> None:
        self._executor = executor or ToolExecutor()

    @property
    def executor(self) -> ToolExecutor:
        """Return the tripwire executor used by this runner."""
        return self._executor

    async def run(
        self,
        call: RawToolCall,
        ctx: ToolContext,
        *,
        origin: Literal["llm", "system"] = "llm",
        approved_rules: frozenset[Any] = frozenset(),
    ) -> GateOutcome:
        """Authorize and, when allowed, execute one tool call."""
        facts = await self._load_facts(call, ctx)
        if call.name == "verify_identity" and facts.attempt_counts >= _BRUTEFORCE_LIMIT:
            await _audit(
                ctx,
                "identity.bruteforce_suspected",
                target=call.name,
                details={"attempts": facts.attempt_counts},
            )
        session = SessionContext(
            conversation_id=ctx.conversation_id,
            now=ctx.now,
            verification=ctx.verification,
            locked=ctx.verification.status is VerificationStatus.LOCKED,
            input_source=ctx.input_source,  # type: ignore[arg-type]
            registration=_registration_state(ctx.registration),
            channel_phone=ctx.channel_phone,
        )
        decision: Decision = PolicyEngine.authorize(
            call,
            session,
            facts,
            origin=origin,
            approved_rules=approved_rules,
        )
        if isinstance(decision, Deny):
            await _audit(
                ctx,
                "policy.tool_blocked",
                target=call.name,
                details={"tool": call.name, "code": decision.code.value},
            )
            return GateOutcome(
                name=call.name,
                call_id=call.call_id,
                decision="deny",
                code=decision.code.value,
            )
        if isinstance(decision, NeedsApproval):
            await _audit(
                ctx,
                "policy.approval_required",
                target=call.name,
                details={
                    "tool": call.name,
                    "rule": decision.rule.value,
                    "risk": decision.risk.value,
                },
            )
            return GateOutcome(
                name=call.name,
                call_id=call.call_id,
                decision="approval",
                code=decision.rule.value,
                rule=decision.rule.value,
                risk=decision.risk.value,
                description=decision.human_description,
            )
        if not isinstance(decision, Allow):  # pragma: no cover - exhaustive union
            raise TypeError(f"unexpected policy decision {decision!r}")
        outcome = await self._executor.execute(decision.call, ctx)
        stripped = outcome.result.strip_to(clearance_for(ctx))
        await _audit(
            ctx,
            "policy.tool_allowed",
            target=call.name,
            details={"tool": call.name, "decision": "allow"},
        )
        await _audit(ctx, "tool.executed", target=call.name, details={"tool": call.name})
        return GateOutcome(
            name=call.name,
            call_id=call.call_id,
            decision="allow",
            payload=stripped,
            state_updates=outcome.state_updates,
            executed=True,
        )

    async def _load_facts(self, call: RawToolCall, ctx: ToolContext) -> PolicyFacts:
        facts = ctx.deps.facts
        base = PolicyFacts(synthetic_data=ctx.deps.settings.synthetic_data)
        name = call.name
        patient_id = _effective_patient_id(ctx)
        patient = await ctx.deps.patients.get(patient_id) if patient_id else None
        if name == "verify_identity":
            failures = await ctx.deps.identity_attempts.count_failures(
                cedula_hash(digits_only(str(call.args.get("cedula", "")))),
                since=ctx.now - timedelta(hours=1),
            )
            return PolicyFacts(
                synthetic_data=base.synthetic_data,
                attempt_counts=failures,
            )
        if name == "register_patient":
            existing = await ctx.deps.patients.find_by_cedula(
                digits_only(str(call.args.get("cedula", "")))
            )
            birth_date = _as_date(call.args.get("birth_date"))
            age = age_on(birth_date, ctx.now.astimezone(facts.tz).date()) if birth_date else None
            return PolicyFacts(
                synthetic_data=base.synthetic_data,
                existing_patient_by_cedula=existing is not None,
                patient_age=age,
                requires_guardian=age is not None and age < _MINOR_AGE,
                guardian_ok=bool(
                    call.args.get("guardian_name") and call.args.get("guardian_cedula")
                ),
            )
        if name in {"cancel_appointment", "reschedule_appointment"} and patient is not None:
            appointment = await ctx.deps.appointments.get(str(call.args.get("appointment_id", "")))
            loaded = PolicyFacts(
                synthetic_data=base.synthetic_data,
                appointment=appointment,
                changes_last_24h=0,
                slot_valid=True,
                patient_age=age_on(patient.birth_date, ctx.now.astimezone(facts.tz).date()),
            )
            if appointment is not None:
                loaded = _with_names(loaded, facts, appointment)
                loaded = PolicyFacts(
                    synthetic_data=loaded.synthetic_data,
                    appointment=loaded.appointment,
                    changes_last_24h=await ctx.deps.appointments.count_changes_since(
                        appointment.id, kind="reschedule", since=ctx.now - timedelta(hours=24)
                    ),
                    slot_valid=True,
                    patient_age=loaded.patient_age,
                    service_name=loaded.service_name,
                    practitioner_name=loaded.practitioner_name,
                )
            if name == "reschedule_appointment":
                slot = await ctx.deps.appointments_service.validate_slot(
                    str(call.args.get("new_slot_id", "")), now=ctx.now
                )
                loaded = PolicyFacts(
                    synthetic_data=loaded.synthetic_data,
                    appointment=loaded.appointment,
                    changes_last_24h=loaded.changes_last_24h,
                    slot_valid=slot is not None,
                    patient_age=loaded.patient_age,
                    service_name=loaded.service_name,
                    practitioner_name=loaded.practitioner_name,
                )
            return loaded
        if name == "book_appointment" and patient is not None:
            slot = await ctx.deps.appointments_service.validate_slot(
                str(call.args.get("slot_id", "")), now=ctx.now
            )
            return await self._booking_facts(patient, slot, facts, ctx)
        return base

    async def _booking_facts(
        self, patient: Patient, slot: Any, facts: Any, ctx: ToolContext
    ) -> PolicyFacts:
        if slot is None:
            return PolicyFacts(slot_valid=False)
        service = facts.service(slot.service_code)
        booking = await ctx.deps.appointments_service.booking_facts(patient, slot)
        prereq_ok = True
        if service.code in _PREREQUISITE_SERVICES:
            prereq_ok = booking.has_prior_consult or booking.has_referral or patient.has_referral
        age = age_on(patient.birth_date, slot.start_at.date())
        age_allowed = True
        if service.min_age is not None:
            age_allowed = age >= service.min_age
        if service.max_age is not None:
            age_allowed = age_allowed and age < service.max_age
        return PolicyFacts(
            slot_valid=True,
            prereq=prereq_ok,
            age_allowed=age_allowed,
            patient_age=age,
            requires_guardian=service.guardian_required,
            guardian_ok=booking.guardian_on_file,
            patient_overlap=booking.overlapping_appointment,
            upcoming_count=booking.upcoming_count,
            service_name=service.name,
            practitioner_name=facts.practitioner(slot.practitioner_id).name,
        )


def _with_names(facts: PolicyFacts, clinic_facts: Any, appointment: Appointment) -> PolicyFacts:
    return PolicyFacts(
        synthetic_data=facts.synthetic_data,
        appointment=appointment,
        changes_last_24h=facts.changes_last_24h,
        slot_valid=facts.slot_valid,
        patient_age=facts.patient_age,
        service_name=clinic_facts.service(appointment.service_code).name,
        practitioner_name=clinic_facts.practitioner(appointment.practitioner_id).name,
    )


def _registration_state(payload: Mapping[str, Any]) -> RegistrationState:
    consent_at = payload.get("consent_at")
    return RegistrationState(
        consent_prompted=bool(payload.get("consent_prompted")),
        consent_confirmed=bool(payload.get("consent_confirmed")),
        consent_at=(
            datetime.fromisoformat(consent_at)
            if isinstance(consent_at, str) and consent_at
            else None
        ),
        consent_text_version=str(payload.get("consent_text_version") or "") or None,
        registered_patient_id=(
            str(payload["registered_patient_id"]) if payload.get("registered_patient_id") else None
        ),
    )


def _effective_patient_id(ctx: ToolContext) -> str | None:
    if ctx.verification.status is VerificationStatus.VERIFIED and ctx.verification.patient_id:
        return ctx.verification.patient_id
    registered = ctx.registration.get("registered_patient_id")
    return str(registered) if registered else None


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return date.fromisoformat(value)
    return None
