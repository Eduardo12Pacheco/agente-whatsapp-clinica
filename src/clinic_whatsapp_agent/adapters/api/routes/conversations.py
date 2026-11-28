"""Conversation, message, operator takeover and agent-context routes (D24)."""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, Query, Request, Response

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    AgentMessageRequest,
    appointment_payload,
    conversation_payload,
    iso,
    message_payload,
    ticket_payload,
)
from clinic_whatsapp_agent.application.dto import Conversation

__all__ = ["router"]

router = APIRouter(tags=["conversations"])

_any_role = require_roles(*ALL_ROLES)


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return int(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii"))
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise ApiError(400, "invalid_cursor", "El cursor de paginación no es válido.") from error


def _encode_cursor(value: int) -> str:
    return base64.urlsafe_b64encode(str(value).encode("ascii")).decode("ascii")


def _decode_time_cursor(cursor: str | None) -> datetime | None:
    if not cursor:
        return None
    try:
        return datetime.fromisoformat(cursor)
    except ValueError as error:
        raise ApiError(400, "invalid_cursor", "El cursor de paginación no es válido.") from error


async def _conversation_or_404(context: Any, conversation_id: str) -> Conversation:
    conversation = await context.container.deps.conversations.get(conversation_id)
    if conversation is None:
        raise ApiError(404, "not_found", "No se encontró la conversación.")
    return cast("Conversation", conversation)


async def _patient_for(context: Any, conversation: Conversation) -> Any:
    if not conversation.patient_id:
        return None
    return await context.container.deps.patients.get(conversation.patient_id)


def _branch_name(context: Any, patient: Any) -> str | None:
    """Resolve the patient's preferred branch to its human name (P0)."""
    if patient is None or not patient.preferred_branch:
        return None
    try:
        return str(context.container.deps.facts.branch(patient.preferred_branch).name)
    except KeyError:
        return None


def _conversation_payload(context: Any, conversation: Conversation, patient: Any) -> dict[str, Any]:
    return conversation_payload(
        conversation, patient=patient, branch_name=_branch_name(context, patient)
    )


@router.get("/conversations")
async def list_conversations(
    request: Request,
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return a page of conversation summaries with status/search filters."""
    context = get_context(request)
    offset = _decode_cursor(cursor)
    rows = await context.container.deps.conversations.list(
        status=status, query=q, limit=offset + limit + 1
    )
    page = rows[offset : offset + limit]
    items = []
    for conversation in page:
        patient = await _patient_for(context, conversation)
        items.append(_conversation_payload(context, conversation, patient))
    next_cursor = _encode_cursor(offset + limit) if len(rows) > offset + limit else None
    return {"items": items, "next_cursor": next_cursor}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one conversation with patient, ticket and upcoming appointments."""
    context = get_context(request)
    conversation = await _conversation_or_404(context, conversation_id)
    patient = await _patient_for(context, conversation)
    tickets = await context.container.deps.tickets.list(conversation_id=conversation_id, limit=1)
    appointments = []
    if patient is not None:
        facts = context.container.deps.facts
        rows = await context.container.deps.appointments.list_for_patient(
            patient.id, now=context.now()
        )
        appointments = [
            appointment_payload(
                item,
                patient=patient,
                service=facts.service(item.service_code),
                practitioner=facts.practitioner(item.practitioner_id),
                branch=facts.branch(item.branch_code),
            )
            for item in rows[:3]
        ]
    payload = _conversation_payload(context, conversation, patient)
    payload["ticket"] = ticket_payload(tickets[0]) if tickets else None
    payload["appointments"] = appointments
    return payload


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    request: Request,
    conversation_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return a page of messages, newest page last, with an older-page cursor."""
    context = get_context(request)
    await _conversation_or_404(context, conversation_id)
    before = _decode_time_cursor(cursor)
    messages = await context.container.deps.conversations.list_messages(
        conversation_id, limit=limit, before=before
    )
    next_cursor = iso(messages[0].created_at) if messages and len(messages) == limit else None
    return {"items": [message_payload(item) for item in messages], "next_cursor": next_cursor}


@router.get("/conversations/{conversation_id}/agent-context")
async def agent_context(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return the last graph state projection used by the Agente tab."""
    context = get_context(request)
    conversation = await _conversation_or_404(context, conversation_id)
    values: dict[str, Any] = {}
    try:
        snapshot = await context.container.graph.aget_state(
            {"configurable": {"thread_id": conversation_id}}
        )
        values = dict(snapshot.values or {})
    except Exception:
        values = {}
    raw_events = [item for item in values.get("events") or [] if isinstance(item, dict)]
    start = 0
    for index, item in enumerate(raw_events):
        if item.get("type") == "turn_start":
            start = index + 1
    tool_calls = [item for item in raw_events[start:] if item.get("type") == "tool_call"]
    policy = [item for item in raw_events[start:] if item.get("type") == "policy"]
    traces = await context.container.traces.list(conversation_id=conversation_id, limit=1)
    return {
        "conversation_id": conversation_id,
        "intent": values.get("intent"),
        "retrieval": values.get("retrieval"),
        "tool_calls": tool_calls,
        "policy_decisions": policy,
        "risk_score": int(values.get("risk_score") or conversation.risk_score),
        "verification": dict(values.get("verification") or conversation.verification),
        "last_run_id": traces[0].run_id if traces else None,
        "trace": traces[0].run_id if traces else None,
    }


@router.post("/conversations/{conversation_id}/takeover")
async def takeover(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Make the calling operator the owner of a conversation (S12)."""
    context = get_context(request)
    await _conversation_or_404(context, conversation_id)
    conversation = await context.container.deps.handoff_service.takeover(
        conversation_id, operator_id=_auth.user.id
    )
    patient = await _patient_for(context, conversation)
    return _conversation_payload(context, conversation, patient)


@router.post("/conversations/{conversation_id}/return")
async def return_to_agent(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Give a human-owned conversation back to the agent (S12)."""
    context = get_context(request)
    await _conversation_or_404(context, conversation_id)
    conversation = await context.container.deps.handoff_service.return_to_agent(conversation_id)
    patient = await _patient_for(context, conversation)
    return _conversation_payload(context, conversation, patient)


@router.post("/conversations/{conversation_id}/close")
async def close_conversation(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Close a conversation; a new inbound message reopens it as ``bot``."""
    context = get_context(request)
    await _conversation_or_404(context, conversation_id)
    conversation = await context.container.deps.handoff_service.close(conversation_id)
    patient = await _patient_for(context, conversation)
    return _conversation_payload(context, conversation, patient)


@router.post("/conversations/{conversation_id}/messages")
async def operator_message(
    request: Request,
    conversation_id: str,
    payload: AgentMessageRequest,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Send an operator reply on a conversation the caller owns."""
    context = get_context(request)
    conversation = await _conversation_or_404(context, conversation_id)
    if conversation.status.value != "human" or conversation.owner_user_id != _auth.user.id:
        raise ApiError(
            403,
            "not_owner",
            "Solo el operador que tomó la conversación puede responder.",
        )
    outbound = await context.container.deps.handoff_service.operator_send(
        conversation_id, payload.text, operator_id=_auth.user.id
    )
    return {
        "id": outbound.idempotency_key,
        "conversation_id": conversation_id,
        "direction": "out",
        "sender": "operator",
        "kind": "text",
        "body": outbound.text,
        "created_at": iso(context.now()),
    }


@router.post("/conversations/{conversation_id}/read", status_code=204)
async def mark_read(
    request: Request,
    conversation_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> Response:
    """Clear the unread counter for one conversation."""
    context = get_context(request)
    await _conversation_or_404(context, conversation_id)
    await context.container.deps.conversations.mark_read(conversation_id)
    return Response(status_code=204)
