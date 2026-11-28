"""Patient list, detail, clinician P3 view and LOPDP erasure routes (D24)."""

from __future__ import annotations

import base64
import binascii
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    appointment_payload,
    clinical_payload,
    conversation_payload,
    iso,
    patient_payload,
)
from clinic_whatsapp_agent.adapters.persistence.privacy import SqlPatientEraser
from clinic_whatsapp_agent.application.dto import AuditEvent
from clinic_whatsapp_agent.application.services.privacy_service import PrivacyService

__all__ = ["EraseRequest", "router"]

router = APIRouter(tags=["patients"])
_any_role = require_roles(*ALL_ROLES)
_clinician = require_roles("clinician")
_admin = require_roles("admin")


class EraseRequest(BaseModel):
    """Confirmation guard for the LOPDP erase action."""

    model_config = ConfigDict(extra="forbid")
    confirm_id: str


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return int(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii"))
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise ApiError(400, "invalid_cursor", "El cursor de paginación no es válido.") from error


def _encode_cursor(value: int) -> str:
    return base64.urlsafe_b64encode(str(value).encode("ascii")).decode("ascii")


def _branch_name(facts: Any, code: str | None) -> str | None:
    """Resolve a branch code to its human name (P0) without failing on stale codes."""
    if not code:
        return None
    try:
        return str(facts.branch(code).name)
    except KeyError:
        return None


@router.get("/patients")
async def list_patients(
    request: Request,
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Search patients (P0-P2 projection only) with cursor pagination."""
    context = get_context(request)
    offset = _decode_cursor(cursor)
    rows = await context.container.deps.patients.search(q or "", limit=offset + limit + 1)
    page = rows[offset : offset + limit]
    facts = context.container.deps.facts
    now = context.now()
    items = []
    for item in page:
        appointments = await context.container.deps.appointments.list_for_patient(
            item.id, include_past=True
        )
        upcoming = sorted(
            (
                appointment
                for appointment in appointments
                if appointment.status.value == "scheduled" and appointment.start_at >= now
            ),
            key=lambda appointment: appointment.start_at,
        )
        payload = patient_payload(item, branch_name=_branch_name(facts, item.preferred_branch))
        payload["appointment_count"] = len(appointments)
        payload["next_appointment"] = (
            appointment_payload(
                upcoming[0],
                patient=item,
                service=facts.service(upcoming[0].service_code),
                practitioner=facts.practitioner(upcoming[0].practitioner_id),
                branch=facts.branch(upcoming[0].branch_code),
            )
            if upcoming
            else None
        )
        items.append(payload)
    return {
        "items": items,
        "next_cursor": _encode_cursor(offset + limit) if len(rows) > offset + limit else None,
    }


@router.get("/patients/{patient_id}")
async def get_patient(
    request: Request,
    patient_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one patient with appointments, conversations and consent."""
    context = get_context(request)
    patient = await context.container.deps.patients.get(patient_id)
    if patient is None:
        raise ApiError(404, "not_found", "No se encontró el paciente.")
    appointments = await context.container.deps.appointments.list_for_patient(
        patient_id, include_past=True
    )
    conversations = await context.container.deps.conversations.list(limit=200)
    patient_conversations = [item for item in conversations if item.patient_id == patient_id]
    facts = context.container.deps.facts
    return {
        "patient": patient_payload(
            patient, branch_name=_branch_name(facts, patient.preferred_branch)
        ),
        "appointments": [
            appointment_payload(
                item,
                patient=patient,
                service=facts.service(item.service_code),
                practitioner=facts.practitioner(item.practitioner_id),
                branch=facts.branch(item.branch_code),
            )
            for item in appointments
        ],
        "conversations": [
            conversation_payload(
                item,
                patient=patient,
                branch_name=_branch_name(facts, patient.preferred_branch),
            )
            for item in patient_conversations
        ],
        "consent": {
            "lopdp_at": iso(patient.consent_lopdp_at),
            "text_version": "2026-11-22",
        },
    }


@router.get("/patients/{patient_id}/clinical")
async def get_clinical(
    request: Request,
    patient_id: str,
    auth: AuthenticatedUser = Depends(_clinician),
) -> dict[str, Any]:
    """Return the P3 clinical record (clinician role only, audited)."""
    context = get_context(request)
    patient = await context.container.deps.patients.get(patient_id)
    if patient is None:
        raise ApiError(404, "not_found", "No se encontró el paciente.")
    record = await context.container.clinical.get_for_patient(patient_id)
    if record is None:
        raise ApiError(404, "not_found", "El paciente no tiene registro clínico.")
    now = context.now()
    await context.container.deps.audit.append(
        AuditEvent(
            ts=now,
            actor_type="operator",
            actor_id=auth.user.id,
            event="clinical.viewed",
            target=patient_id,
            details={"patient_id": patient_id},
        )
    )
    await context.container.events.publish(
        "audit.appended", {"event": "clinical.viewed", "target": patient_id}
    )
    return clinical_payload(record)


@router.post("/patients/{patient_id}/erase")
async def erase_patient(
    request: Request,
    patient_id: str,
    payload: EraseRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Anonymise P1-P3 data after an explicit id confirmation (admin only)."""
    if payload.confirm_id != patient_id:
        raise ApiError(
            400,
            "confirmation_mismatch",
            "Escriba el identificador exacto del paciente para confirmar.",
        )
    context = get_context(request)
    service = PrivacyService(
        SqlPatientEraser(context.container.session_factory), context.container.deps.audit
    )
    now = context.now()
    outcome = await service.erase(patient_id, now=now, actor_id=auth.user.id)
    if not outcome.existed:
        raise ApiError(404, "not_found", "No se encontró el paciente.")
    await context.container.events.publish(
        "conversation.updated", {"patient_id": patient_id, "event": "privacy.erased"}
    )
    return {
        "erased_at": iso(now),
        "patient_id": patient_id,
        "cancelled_appointments": outcome.cancelled_appointments,
        "anonymised_conversations": outcome.anonymised_conversations,
        "anonymised_messages": outcome.anonymised_messages,
    }
