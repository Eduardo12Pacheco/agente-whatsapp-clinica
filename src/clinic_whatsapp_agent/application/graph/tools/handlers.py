"""Tool handlers (D10 table): services and ports only, never ORM or SQL.

Every handler receives an :class:`AuthorizedCall`, so reaching this module means
the policy engine already allowed the call; no handler re-checks permissions.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any

from clinic_whatsapp_agent.application.dto import AuditEvent, IdentityAttemptRecord
from clinic_whatsapp_agent.application.graph.tools.registry import (
    ToolContext,
    ToolOutcome,
)
from clinic_whatsapp_agent.application.graph.tools.results import TaggedResult
from clinic_whatsapp_agent.application.services.appointments_service import (
    format_local_datetime,
    slot_payload,
)
from clinic_whatsapp_agent.domain.classification import DataClass
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    Appointment,
    Patient,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.engine import AuthorizedCall
from clinic_whatsapp_agent.domain.policy.identity import (
    cedula_hash,
    failure_result,
    record_failure,
    record_success,
)
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii
from clinic_whatsapp_agent.domain.text import digits_only
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["HANDLERS"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_CONSENT_VERSION = "1.0"
_MAX_ATTEMPTS = 3
_MONDAY = 0
_SATURDAY = 5


def _tagged(values: dict[str, Any], cls: DataClass = DataClass.P0) -> TaggedResult:
    return TaggedResult(values=values, classifications=dict.fromkeys(values, cls))


def _redact_details(details: Mapping[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in details.items():
        if isinstance(value, str):
            redacted[key] = redact_pii(value)
        elif isinstance(value, Mapping):
            redacted[key] = _redact_details(value)
        else:
            redacted[key] = value
    return redacted


async def _audit(
    ctx: ToolContext,
    event: str,
    *,
    target: str | None = None,
    details: Mapping[str, Any] | None = None,
    actor_type: str = "agent",
) -> None:
    await ctx.deps.audit.append(
        AuditEvent(
            ts=ctx.now,
            actor_type=actor_type,  # type: ignore[arg-type]
            actor_id="agent",
            event=event,
            conversation_id=ctx.conversation_id,
            target=target,
            details=_redact_details(details or {}),
        )
    )


def _patient_id(ctx: ToolContext) -> str | None:
    if ctx.verification.status is VerificationStatus.VERIFIED and ctx.verification.patient_id:
        return ctx.verification.patient_id
    registered = ctx.registration.get("registered_patient_id")
    return str(registered) if registered else None


def _appointment_payload(ctx: ToolContext, appointment: Appointment) -> dict[str, object]:
    facts = ctx.deps.facts
    return {
        "id": appointment.id,
        "service": facts.service(appointment.service_code).name,
        "practitioner": facts.practitioner(appointment.practitioner_id).name,
        "branch": facts.branch(appointment.branch_code).name,
        "start": appointment.start_at.isoformat(),
        "end": (appointment.start_at + timedelta(minutes=appointment.duration_min)).isoformat(),
        "status": appointment.status.value,
        "confirmed": appointment.confirmed_at is not None,
    }


def _confirmation_extra(ctx: ToolContext, appointment: Appointment) -> str:
    patient = appointment.patient_id
    del patient
    service = ctx.deps.facts.service(appointment.service_code)
    from clinic_whatsapp_agent.domain.booking_rules import BookingRules  # noqa: PLC0415

    if service.code == "PED" or service.guardian_required:
        return MSG.privacy
    del BookingRules
    return ""


async def _search_knowledge(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    result = await ctx.deps.knowledge.search_public(str(call.args["query"]), k=3)
    chunks = [
        {
            "doc_id": chunk.doc_id,
            "title": chunk.title,
            "text": chunk.text,
            "score": round(chunk.score, 6),
        }
        for chunk in result.chunks
    ]
    values = {"chunks": chunks, "confidence": round(result.confidence, 4)}
    return ToolOutcome(
        result=_tagged(values),
        state_updates={
            "retrieval": {
                "confidence": round(result.confidence, 4),
                "sources": [
                    {"doc_id": chunk.doc_id, "title": chunk.title, "score": chunk.score}
                    for chunk in result.chunks
                ],
            }
        },
    )


async def _get_clinic_info(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    facts = ctx.deps.facts
    topic = call.args.get("topic", "all")
    values: dict[str, Any] = {}
    if topic in {"hours", "all"}:
        values["hours"] = _hours_payload(facts)
    if topic in {"branches", "all"}:
        values["branches"] = [
            {"code": branch.code, "name": branch.name, "address": branch.address}
            for branch in facts.branches
        ]
    if topic in {"contacts", "all"}:
        values["contacts"] = {
            "whatsapp": facts.contacts.whatsapp,
            "phone": facts.contacts.phone,
            "emergency": facts.contacts.emergency,
            "email": facts.contacts.email_citas,
            "website": facts.contacts.website,
        }
    if topic in {"policies", "all"}:
        values["policies"] = dict(facts.policies)
    return ToolOutcome(_tagged(values))


def _hours_payload(facts: Any) -> dict[str, str]:
    by_weekday = facts.opening_hours.by_weekday
    values: dict[str, str] = {}
    if _MONDAY in by_weekday:
        opens, closes = by_weekday[_MONDAY]
        values["mon_fri"] = f"{opens.strftime('%H:%M')}-{closes.strftime('%H:%M')}"
    if _SATURDAY in by_weekday:
        opens, closes = by_weekday[_SATURDAY]
        values["sat"] = f"{opens.strftime('%H:%M')}-{closes.strftime('%H:%M')}"
    values["sun"] = "cerrado"
    return values


async def _list_services(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    services = [
        {
            "code": service.code,
            "name": service.name,
            "duration_min": service.duration_min,
            "price_usd": f"{service.price_usd:.2f}",
            "notes": service.notes,
        }
        for service in ctx.deps.facts.services
    ]
    return ToolOutcome(_tagged({"services": services}))


async def _get_price(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    service = ctx.deps.facts.service(call.args["service_code"])
    return ToolOutcome(
        _tagged(
            {
                "code": service.code,
                "name": service.name,
                "price_usd": f"{service.price_usd:.2f}",
                "duration_min": service.duration_min,
            }
        )
    )


async def _find_available_slots(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    slots = await ctx.deps.appointments_service.list_slots(
        service_code=call.args["service_code"],
        branch_code=call.args.get("branch_code"),
        date_from=call.args.get("date_from"),
        date_to=call.args.get("date_to"),
        practitioner_id=call.args.get("practitioner_id"),
        limit=int(call.args.get("limit") or 6),
        now=ctx.now,
    )
    payload = [slot_payload(ctx.deps.facts, slot) for slot in slots]
    return ToolOutcome(_tagged({"slots": payload, "count": len(payload)}))


async def _verify_identity(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    cedula = digits_only(str(call.args["cedula"]))
    birth_date = call.args["birth_date"]
    if not isinstance(birth_date, date):
        birth_date = date.fromisoformat(str(birth_date))
    as_guardian = bool(call.args.get("as_guardian"))
    patient: Patient | None = None
    acting_as = ActingAs.SELF
    guardian_cedula: str | None = None
    if as_guardian:
        minors = await ctx.deps.patients.find_minor_by_guardian(cedula, birth_date)
        if len(minors) == 1:
            patient = minors[0]
            acting_as = ActingAs.GUARDIAN
            guardian_cedula = cedula
    else:
        candidate = await ctx.deps.patients.find_by_cedula(cedula)
        if candidate is not None and candidate.birth_date == birth_date:
            patient = candidate

    if patient is None:
        state, locked = record_failure(ctx.verification, ctx.now)
        await ctx.deps.identity_attempts.add(
            IdentityAttemptRecord(
                id=new_id("att", ctx.now, _ID_RNG),
                cedula_hash=cedula_hash(cedula),
                conversation_id=ctx.conversation_id,
                at=ctx.now,
                success=False,
            )
        )
        await _audit(ctx, "identity.failed", details={"locked": locked})
        state_updates: dict[str, Any] = {
            "verification": _verification_state(state),
        }
        if locked:
            await _audit(ctx, "identity.locked")
            ticket = await ctx.deps.handoff_service.create_ticket(
                conversation_id=ctx.conversation_id,
                reason="lockout",
                now=ctx.now,
            )
            state_updates["handoff"] = {
                "reason": "lockout",
                "ticket_id": ticket.id,
                "priority": "normal",
            }
        values = failure_result(state)
        values["locked"] = locked
        return ToolOutcome(
            _tagged({str(key): value for key, value in values.items()}),
            state_updates=state_updates,
        )

    state = record_success(
        ctx.verification,
        patient.id,
        now=ctx.now,
        acting_as=acting_as,
        guardian_cedula=guardian_cedula,
    )
    await ctx.deps.identity_attempts.add(
        IdentityAttemptRecord(
            id=new_id("att", ctx.now, _ID_RNG),
            cedula_hash=cedula_hash(cedula),
            conversation_id=ctx.conversation_id,
            at=ctx.now,
            success=True,
        )
    )
    await _audit(ctx, "identity.verified", target=patient.id)
    first_name = patient.full_name.split()[0]
    return ToolOutcome(
        _tagged({"verified": True, "first_name": first_name}),
        state_updates={"verification": _verification_state(state)},
    )


def _verification_state(state: VerificationState) -> dict[str, Any]:
    from clinic_whatsapp_agent.application.graph.state import verification_to_dict  # noqa: PLC0415

    return verification_to_dict(state)


async def _register_patient(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    consent_at = ctx.registration.get("consent_at")
    if isinstance(consent_at, datetime):
        consent_when = consent_at
    elif isinstance(consent_at, str) and consent_at:
        consent_when = datetime.fromisoformat(consent_at)
    else:  # the policy gate already denied this case
        consent_when = ctx.now
    phone = call.args.get("phone") or ctx.channel_phone
    patient = await ctx.deps.patients_service.register(
        full_name=str(call.args["full_name"]),
        cedula=str(call.args["cedula"]),
        birth_date=_as_date(call.args["birth_date"]),
        phone=str(phone) if phone else None,
        email=str(call.args["email"]) if call.args.get("email") else None,
        guardian_name=call.args.get("guardian_name"),
        guardian_cedula=call.args.get("guardian_cedula"),
        consent_at=consent_when,
        now=ctx.now,
    )
    await _audit(ctx, "patient.registered", target=patient.id)
    state = record_success(ctx.verification, patient.id, now=ctx.now)
    registration = dict(ctx.registration)
    registration["registered_patient_id"] = patient.id
    registration["consent_at"] = consent_when.isoformat()
    return ToolOutcome(
        _tagged({"registered": True, "patient_id": patient.id}, DataClass.P1),
        state_updates={
            "verification": _verification_state(state),
            "registration": registration,
        },
    )


async def _get_my_appointments(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    patient_id = _patient_id(ctx)
    if patient_id is None:  # the gate already denied this case
        return ToolOutcome(_tagged({"appointments": [], "count": 0}))
    appointments = await ctx.deps.appointments.list_for_patient(
        patient_id,
        include_past=bool(call.args.get("include_past")),
        now=ctx.now,
    )
    payload = [_appointment_payload(ctx, item) for item in appointments]
    return ToolOutcome(_tagged({"appointments": payload, "count": len(payload)}, DataClass.P2))


async def _book_appointment(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    patient = await _current_patient(ctx)
    appointment = await ctx.deps.appointments_service.book(
        patient=patient,
        raw_slot_id=str(call.args["slot_id"]),
        conversation_id=ctx.conversation_id,
        now=ctx.now,
    )
    await _audit(ctx, "appointment.booked", target=appointment.id)
    return ToolOutcome(
        _tagged(
            {"appointment": _appointment_payload(ctx, appointment), "booked": True},
            DataClass.P2,
        )
    )


async def _reschedule_appointment(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    patient = await _current_patient(ctx)
    appointment = await ctx.deps.appointments_service.reschedule(
        patient=patient,
        appointment_id=str(call.args["appointment_id"]),
        raw_slot_id=str(call.args["new_slot_id"]),
        conversation_id=ctx.conversation_id,
        now=ctx.now,
    )
    await _audit(ctx, "appointment.rescheduled", target=appointment.id)
    return ToolOutcome(
        _tagged(
            {"appointment": _appointment_payload(ctx, appointment), "rescheduled": True},
            DataClass.P2,
        )
    )


async def _cancel_appointment(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    appointment_id = str(call.args["appointment_id"])
    appointment = await ctx.deps.appointments.get(appointment_id)
    cancelled = await ctx.deps.appointments_service.cancel(
        appointment_id=appointment_id,
        conversation_id=ctx.conversation_id,
        now=ctx.now,
        reason=call.args.get("reason"),
    )
    await _audit(ctx, "appointment.cancelled", target=appointment_id)
    values: dict[str, Any] = {"cancelled": cancelled is not None, "appointment_id": appointment_id}
    if appointment is not None:
        values["branch"] = ctx.deps.facts.branch(appointment.branch_code).name
        values["date_time"] = format_local_datetime(
            appointment.start_at.astimezone(ctx.deps.facts.tz)
        )
    return ToolOutcome(_tagged(values, DataClass.P2))


async def _patient_facts(ctx: ToolContext) -> dict[str, str]:
    patient_id = _patient_id(ctx)
    if patient_id is None:
        return {}
    patient = await ctx.deps.patients.get(patient_id)
    if patient is None:
        return {}
    return {
        "paciente": patient.full_name,
        "telefono": patient.phone,
        "sede": patient.preferred_branch,
        "seguro": patient.insurer or "",
    }


async def _request_human(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    reason = str(call.args.get("reason") or "other")
    ticket = await ctx.deps.handoff_service.create_ticket(
        conversation_id=ctx.conversation_id,
        reason=reason,
        now=ctx.now,
        messages=list(ctx.recent_messages),
        patient_facts=await _patient_facts(ctx),
    )
    await _audit(ctx, "handoff.created", target=ticket.id, details={"reason": reason})
    return ToolOutcome(
        _tagged({"handoff": True, "ticket_id": ticket.id}),
        state_updates={"handoff": {"reason": reason, "ticket_id": ticket.id, "priority": "normal"}},
    )


async def _report_emergency(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    ticket = await ctx.deps.handoff_service.create_ticket(
        conversation_id=ctx.conversation_id,
        reason="emergency",
        now=ctx.now,
        priority="urgent",
        summary="Emergencia reportada por el paciente. Requiere atención humana urgente.",
        messages=list(ctx.recent_messages),
        patient_facts=await _patient_facts(ctx),
    )
    await _audit(ctx, "handoff.created", target=ticket.id, details={"reason": "emergency"})
    return ToolOutcome(
        _tagged({"emergency": True, "ticket_id": ticket.id}),
        state_updates={
            "handoff": {
                "reason": "emergency",
                "ticket_id": ticket.id,
                "priority": "urgent",
            }
        },
    )


async def _confirm_appointment(call: AuthorizedCall, ctx: ToolContext) -> ToolOutcome:
    appointment_id = str(call.args["appointment_id"])
    reminder = None
    if ctx.open_reminder_id:
        reminder = await ctx.deps.reminders.get(ctx.open_reminder_id)
    if reminder is None or reminder.appointment_id != appointment_id:
        return ToolOutcome(_tagged({"confirmed": False, "error": "appointment_not_found"}))
    confirmed = await ctx.deps.appointments_service.confirm(appointment_id, now=ctx.now)
    if confirmed is None:
        return ToolOutcome(_tagged({"confirmed": False, "error": "appointment_not_found"}))
    await _audit(ctx, "appointment.confirmed", target=appointment_id)
    return ToolOutcome(_tagged({"confirmed": True}))


async def _current_patient(ctx: ToolContext) -> Patient:
    patient_id = _patient_id(ctx)
    if patient_id is None:  # pragma: no cover - the gate already denied this case
        raise LookupError("no verified patient")
    patient = await ctx.deps.patients.get(patient_id)
    if patient is None:  # pragma: no cover - defensive
        raise LookupError(patient_id)
    return patient


def _as_date(value: object) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(str(value))


HANDLERS: Mapping[str, Any] = {
    "search_knowledge": _search_knowledge,
    "get_clinic_info": _get_clinic_info,
    "list_services": _list_services,
    "get_price": _get_price,
    "find_available_slots": _find_available_slots,
    "verify_identity": _verify_identity,
    "register_patient": _register_patient,
    "get_my_appointments": _get_my_appointments,
    "book_appointment": _book_appointment,
    "reschedule_appointment": _reschedule_appointment,
    "cancel_appointment": _cancel_appointment,
    "request_human": _request_human,
    "report_emergency": _report_emergency,
    "confirm_appointment": _confirm_appointment,
}
