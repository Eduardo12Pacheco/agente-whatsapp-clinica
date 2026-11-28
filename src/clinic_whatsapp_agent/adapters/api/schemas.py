"""Pydantic request models and JSON serialisers for the local REST API (D24).

Responses are plain dictionaries built by the helpers here so the OpenAPI
schema stays stable and every P1/P2 field is explicitly allow-listed (never a
raw ORM or domain object dump).
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from clinic_whatsapp_agent.application.clinical_ports import ClinicalRecord
from clinic_whatsapp_agent.application.dto import (
    Approval,
    AuditEntry,
    Conversation,
    EvalRun,
    Message,
    Reminder,
    Ticket,
    TraceRecord,
    User,
)
from clinic_whatsapp_agent.application.events import AgentEvent
from clinic_whatsapp_agent.domain.models import Appointment, Branch, Patient, Practitioner, Service

__all__ = [
    "AdvanceClockRequest",
    "AgentMessageRequest",
    "EvalRunRequest",
    "KnowledgeSearchRequest",
    "LoginRequest",
    "ModelSettingsRequest",
    "OpenAIKeyRequest",
    "RejectApprovalRequest",
    "SeedRequest",
    "SimulatorAttachment",
    "SimulatorMessageRequest",
    "UserCreateRequest",
    "UserPatchRequest",
    "appointment_payload",
    "approval_payload",
    "audit_payload",
    "branch_payload",
    "clinical_payload",
    "conversation_payload",
    "eval_run_payload",
    "event_payload",
    "iso",
    "message_payload",
    "patient_payload",
    "practitioner_payload",
    "reminder_payload",
    "service_payload",
    "ticket_payload",
    "trace_payload",
    "user_payload",
]


_CLINIC_TZ = ZoneInfo("America/Guayaquil")


def iso(value: datetime | date | None) -> str | None:
    """Render an API timestamp in clinic-local ISO-8601 (or ``None``)."""
    if value is None:
        return None
    if isinstance(value, datetime) and value.tzinfo is not None:
        value = value.astimezone(_CLINIC_TZ)
    return value.isoformat()


def _decimal(value: Decimal | float | int | None) -> float | None:
    return float(value) if value is not None else None


# ---------------------------------------------------------------- requests


class LoginRequest(BaseModel):
    """Operator credentials."""

    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class SimulatorAttachment(BaseModel):
    """Attachment preset selected in the WhatsApp simulator (D19)."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["voice", "image", "document", "sticker", "location"]
    preset_id: str


class SimulatorMessageRequest(BaseModel):
    """One message posted from the simulator phone (D19)."""

    model_config = ConfigDict(extra="forbid")
    phone: str = Field(min_length=6, max_length=32)
    name: str | None = Field(default=None, max_length=160)
    text: str | None = Field(default=None, max_length=8000)
    attachment: SimulatorAttachment | None = None
    quick_reply: str | None = Field(default=None, max_length=80)
    scenario_id: str | None = Field(default=None, max_length=64)
    client_message_id: str | None = Field(default=None, max_length=160)


class AgentMessageRequest(BaseModel):
    """Operator reply on a human-owned conversation."""

    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=8000)


class RejectApprovalRequest(BaseModel):
    """Mandatory rejection reason (S20)."""

    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=2000)


class KnowledgeSearchRequest(BaseModel):
    """Operator/public knowledge search (S84)."""

    model_config = ConfigDict(extra="forbid")
    scope: Literal["public", "operator"] = "operator"
    q: str = Field(min_length=1, max_length=500)
    k: int = Field(default=5, ge=1, le=20)


class ModelSettingsRequest(BaseModel):
    """Non-secret model settings written from the Ajustes card."""

    model_config = ConfigDict(extra="forbid")
    provider: Literal["ollama", "openai", "fake"] | None = None
    chat_model: str | None = Field(default=None, min_length=1, max_length=120)
    embed_provider: Literal["ollama", "openai", "fake"] | None = None
    embed_model: str | None = Field(default=None, min_length=1, max_length=120)
    ollama_url: str | None = Field(default=None, max_length=300)
    openai_model: str | None = Field(default=None, max_length=120)


class OpenAIKeyRequest(BaseModel):
    """Write-only OpenAI API key."""

    model_config = ConfigDict(extra="forbid")
    api_key: str = Field(min_length=8, max_length=400)


class SeedRequest(BaseModel):
    """Load the deterministic demo data (optionally resetting business rows)."""

    model_config = ConfigDict(extra="forbid")
    reset: bool = False


class AdvanceClockRequest(BaseModel):
    """Advance the in-process demo/frozen clock."""

    model_config = ConfigDict(extra="forbid")
    minutes: int = Field(ge=-10080, le=10080)


class EvalRunRequest(BaseModel):
    """Start a background evaluation run."""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["fake", "current"] = "fake"
    group: str | None = Field(default=None, max_length=40)


class UserCreateRequest(BaseModel):
    """Create one local operator account."""

    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9_.-]+$")
    role: Literal["recepcion", "clinician", "admin"]
    password: str = Field(min_length=8, max_length=256)


class UserPatchRequest(BaseModel):
    """Change a user's role, disabled flag or password."""

    model_config = ConfigDict(extra="forbid")
    role: Literal["recepcion", "clinician", "admin"] | None = None
    disabled: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=256)


# ---------------------------------------------------------------- responses


def conversation_payload(
    conversation: Conversation,
    *,
    patient: Patient | None = None,
    branch_name: str | None = None,
) -> dict[str, Any]:
    """Serialise a conversation plus the P1/P2 patient projection."""
    payload: dict[str, Any] = {
        "id": conversation.id,
        "channel": conversation.channel,
        "external_chat_id": conversation.external_chat_id,
        "display_name": conversation.display_name,
        "patient_id": conversation.patient_id,
        "status": conversation.status.value,
        "verification": dict(conversation.verification),
        "owner_user_id": conversation.owner_user_id,
        "risk_score": conversation.risk_score,
        "notice_sent_at": iso(conversation.notice_sent_at),
        "last_activity_at": iso(conversation.last_activity_at),
        "unread_count": conversation.unread_count,
        "open_reminder_id": conversation.open_reminder_id,
        "scenario_id": conversation.scenario_id,
        "created_at": iso(conversation.created_at),
        "updated_at": iso(conversation.updated_at),
        "last_message_preview": conversation.last_message_preview,
        "phone_match": _phone_match(conversation, patient),
        "patient": (
            patient_payload(patient, branch_name=branch_name) if patient is not None else None
        ),
    }
    return payload


def _phone_match(conversation: Conversation, patient: Patient | None) -> dict[str, Any] | None:
    if patient is None:
        return None
    digits = "".join(
        character for character in conversation.external_chat_id if character.isdigit()
    )
    phone = "".join(character for character in (patient.phone or "") if character.isdigit())
    if not phone:
        return None
    return {"patient_id": patient.id, "matches": phone.endswith(digits[-9:])}


def message_payload(message: Message) -> dict[str, Any]:
    """Serialise one stored message (P2 body, P4 envelope metadata redacted)."""
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "direction": message.direction,
        "sender": message.sender,
        "kind": message.kind,
        "body": message.body,
        "meta": dict(message.meta),
        "created_at": iso(message.created_at),
    }


def patient_payload(patient: Patient, *, branch_name: str | None = None) -> dict[str, Any]:
    """Serialise only P0-P2 patient fields (never clinical data)."""
    return {
        "id": patient.id,
        "full_name": patient.full_name,
        "cedula": patient.cedula,
        "birth_date": iso(patient.birth_date),
        "sex": patient.sex,
        "phone": patient.phone,
        "email": patient.email,
        "preferred_branch": patient.preferred_branch,
        "preferred_branch_name": branch_name,
        "insurer": patient.insurer,
        "guardian_name": patient.guardian_name,
        "guardian_cedula": patient.guardian_cedula,
        "consent_lopdp_at": iso(patient.consent_lopdp_at),
        "reminder_opt_in": patient.reminder_opt_in,
        "has_referral": patient.has_referral,
    }


def clinical_payload(record: ClinicalRecord) -> dict[str, Any]:
    """Serialise a P3 record for the clinician route only."""
    return {
        "id": record.id,
        "patient_id": record.patient_id,
        "allergies": record.allergies,
        "treatment_plan": record.treatment_plan,
        "notes": record.notes,
        "last_diagnosis": record.last_diagnosis,
        "updated_at": iso(record.updated_at),
    }


def appointment_payload(
    appointment: Appointment,
    *,
    patient: Patient | None = None,
    service: Service | None = None,
    practitioner: Practitioner | None = None,
    branch: Branch | None = None,
) -> dict[str, Any]:
    """Serialise an appointment with human-readable catalog labels."""
    return {
        "id": appointment.id,
        "patient_id": appointment.patient_id,
        "patient_name": patient.full_name if patient is not None else None,
        "practitioner_id": appointment.practitioner_id,
        "practitioner_name": practitioner.name if practitioner is not None else None,
        "branch_code": appointment.branch_code,
        "branch_name": branch.name if branch is not None else None,
        "service_code": appointment.service_code,
        "service_name": service.name if service is not None else None,
        "start_at": iso(appointment.start_at),
        "end_at": iso(appointment.start_at + timedelta(minutes=appointment.duration_min)),
        "status": appointment.status.value,
        "created_via": appointment.created_via,
        "created_conversation_id": appointment.created_conversation_id,
        "confirmed_at": iso(appointment.confirmed_at),
    }


def branch_payload(branch: Branch) -> dict[str, Any]:
    return {
        "code": branch.code,
        "name": branch.name,
        "address": branch.address,
        "lat": branch.lat,
        "lon": branch.lon,
    }


def practitioner_payload(practitioner: Practitioner) -> dict[str, Any]:
    return {
        "id": practitioner.id,
        "name": practitioner.name,
        "specialty": practitioner.specialty,
        "schedule": {str(day): branch for day, branch in practitioner.schedule.items()},
    }


def service_payload(service: Service) -> dict[str, Any]:
    return {
        "code": service.code,
        "name": service.name,
        "duration_min": service.duration_min,
        "price_usd": _decimal(service.price_usd),
        "practitioners": list(service.practitioners),
        "notes": service.notes,
    }


def approval_payload(approval: Approval) -> dict[str, Any]:
    return {
        "id": approval.id,
        "conversation_id": approval.conversation_id,
        "tool": approval.tool,
        "args": dict(approval.args),
        "patient_id": approval.patient_id,
        "risk": approval.risk,
        "rule": approval.rule,
        "description": approval.description,
        "status": approval.status,
        "reason": approval.reason,
        "requested_at": iso(approval.requested_at),
        "expires_at": iso(approval.expires_at),
        "decided_by": approval.decided_by,
        "decided_at": iso(approval.decided_at),
    }


def ticket_payload(ticket: Ticket) -> dict[str, Any]:
    return {
        "id": ticket.id,
        "conversation_id": ticket.conversation_id,
        "reason": ticket.reason,
        "priority": ticket.priority,
        "summary": ticket.summary,
        "status": ticket.status,
        "created_at": iso(ticket.created_at),
        "taken_by": ticket.taken_by,
        "closed_at": iso(ticket.closed_at),
    }


def reminder_payload(reminder: Reminder) -> dict[str, Any]:
    return {
        "id": reminder.id,
        "appointment_id": reminder.appointment_id,
        "kind": reminder.kind,
        "due_at": iso(reminder.due_at),
        "status": reminder.status,
        "sent_at": iso(reminder.sent_at),
        "conversation_id": reminder.conversation_id,
        "replied_at": iso(reminder.replied_at),
        "reply_action": reminder.reply_action,
        "skip_reason": reminder.skip_reason,
    }


def audit_payload(entry: AuditEntry) -> dict[str, Any]:
    return {
        "seq": entry.seq,
        "ts": iso(entry.ts),
        "actor_type": entry.actor_type,
        "actor_id": entry.actor_id,
        "event": entry.event,
        "conversation_id": entry.conversation_id,
        "target": entry.target,
        "details": dict(entry.details),
        "prev_hash": entry.prev_hash,
        "hash": entry.hash,
    }


def trace_payload(trace: TraceRecord) -> dict[str, Any]:
    return {
        "id": trace.id,
        "conversation_id": trace.conversation_id,
        "run_id": trace.run_id,
        "started_at": iso(trace.started_at),
        "duration_ms": trace.duration_ms,
        "status": trace.status,
        "model": trace.model,
        "input_tokens": trace.input_tokens,
        "output_tokens": trace.output_tokens,
        "steps": list(trace.steps),
        "policy": dict(trace.policy),
    }


def user_payload(user: User) -> dict[str, Any]:
    """Never include the password hash."""
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "disabled": user.disabled,
        "created_at": iso(user.created_at),
    }


def eval_run_payload(run: EvalRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "started_at": iso(run.started_at),
        "mode": run.mode,
        "model": run.model,
        "summary": dict(run.summary),
        "report_path": run.report_path,
    }


def event_payload(event: AgentEvent) -> dict[str, Any]:
    """Serialise one typed agent event for the simulator response."""
    data = asdict(event) if is_dataclass(event) else dict(event)
    data["type"] = type(event).__name__.removesuffix("Event").lower()
    return data
