"""Signed webjs webhooks and link/unlink flow (D21/D22/S40/S41)."""

from __future__ import annotations

import json
import time
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.channels.signing import verify as verify_signature
from clinic_whatsapp_agent.adapters.channels.webjs import (
    WebjsChannel,
    WebjsContractError,
    WebjsSidecarError,
    parse_inbound,
    shared_secret,
)
from clinic_whatsapp_agent.application.dto import AuditEvent
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["router"]

router = APIRouter(tags=["channels"])
_any_role = require_roles(*ALL_ROLES)
_admin = require_roles("admin")
_MAX_BODY_BYTES = 3 * 1024 * 1024


class WebjsStatusEvent(BaseModel):
    """State pushed by the sidecar (D21)."""

    state: str = Field(min_length=1)
    detail: str | None = None


class WebjsLinkRequest(BaseModel):
    """Explicit ToS-risk acknowledgement required before linking (S40)."""

    acknowledge_tos_risk: bool = False
    text_version: str = ""


async def verify_webjs_request(request: Request) -> bytes:
    """Verify the raw-body HMAC and return the exact bytes (dependency)."""
    context = get_context(request)
    body = await request.body()
    if len(body) > _MAX_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "El cuerpo de la solicitud es demasiado grande.")
    timestamp = request.headers.get("x-clinic-timestamp")
    signature = request.headers.get("x-clinic-signature")
    if not timestamp or not signature:
        raise ApiError(401, "invalid_signature", "Falta la firma de la solicitud.")
    query = request.url.query
    path = request.url.path + (f"?{query}" if query else "")
    settings = context.container.settings
    valid = verify_signature(
        shared_secret(settings),
        request.method,
        path,
        body,
        timestamp,
        signature,
        # The sidecar signs with wall time; the business/demo clock may be far away.
        now=int(time.time()),
    )
    if not valid:
        raise ApiError(401, "invalid_signature", "La firma de la solicitud no es válida.")
    request.state.webjs_body = body
    return body


@router.post("/channels/webjs/inbound")
async def webjs_inbound(
    request: Request,
    body: bytes = Depends(verify_webjs_request),
) -> dict[str, Any]:
    """Parse ``clinic.webjs.inbound/v1`` and run the shared conversation path."""
    context = get_context(request)
    try:
        raw = json.loads(body)
        if not isinstance(raw, dict):
            raise WebjsContractError("payload must be a JSON object")
        message = parse_inbound(raw)
    except (ValueError, WebjsContractError) as error:
        raise ApiError(400, "invalid_contract", str(error)) from error
    if message.received_at is None:
        message = replace(message, received_at=context.now())
    result = await context.container.conversation_service.handle_inbound(message)
    return {
        "accepted": True,
        "duplicate": result.duplicate,
        "conversation_id": result.conversation_id,
    }


@router.post("/channels/webjs/status-events", status_code=204)
async def webjs_status_events(
    request: Request,
    payload: WebjsStatusEvent,
    _body: bytes = Depends(verify_webjs_request),
) -> Response:
    """Cache the sidecar state and fan it out to the UI over SSE."""
    context = get_context(request)
    channel = context.container.channels.get("webjs")
    if isinstance(channel, WebjsChannel):
        channel.record_status_event(payload.state, detail=payload.detail)
    await context.container.events.publish(
        "channel.status",
        {"channel": "webjs", "state": payload.state, "detail": payload.detail},
    )
    return Response(status_code=204)


@router.get("/channels/webjs/status")
async def webjs_status(
    request: Request,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return the webjs connection state for Ajustes > Canales."""
    context = get_context(request)
    settings = context.container.settings
    channel = context.container.channels.get("webjs")
    if isinstance(channel, WebjsChannel):
        payload = await channel.status_payload()
        payload["enabled"] = settings.webjs_enabled
        return payload
    return {
        "enabled": settings.webjs_enabled,
        "state": "disabled" if not settings.webjs_enabled else "unavailable",
        "qr_data_url": None,
        "qr_updated_at": None,
        "me": None,
        "since": None,
        "reconnect_attempts": 0,
        "sidecar_reachable": False,
    }


@router.post("/channels/webjs/link")
async def webjs_link(
    request: Request,
    payload: WebjsLinkRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Audit the ToS acknowledgement and ask the sidecar to start (S40)."""
    context = get_context(request)
    if not payload.acknowledge_tos_risk or payload.text_version != MSG.webjs_risk_version:
        raise ApiError(
            400,
            "tos_ack_required",
            "Debe confirmar el riesgo de los Términos de Servicio antes de vincular.",
        )
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="channel.webjs.link_requested",
            details={"text_version": payload.text_version, "acknowledged": True},
        )
    )
    channel = context.container.channels.get("webjs")
    if not isinstance(channel, WebjsChannel):
        raise ApiError(503, "webjs_unavailable", "El canal de WhatsApp no está habilitado.")
    try:
        data = await channel.link()
    except WebjsSidecarError as error:
        raise ApiError(
            503,
            "sidecar_unavailable",
            "No se pudo contactar el servicio de WhatsApp.",
            details={"detail": error.detail},
        ) from error
    state = str(data.get("state") or "starting")
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="channel.webjs.linked",
            details={"state": state},
        )
    )
    return {"state": state}


@router.post("/channels/webjs/unlink")
async def webjs_unlink(
    request: Request,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Ask the sidecar to log out and remove the local session."""
    context = get_context(request)
    channel = context.container.channels.get("webjs")
    if not isinstance(channel, WebjsChannel):
        raise ApiError(503, "webjs_unavailable", "El canal de WhatsApp no está habilitado.")
    try:
        await channel.unlink()
    except WebjsSidecarError as error:
        raise ApiError(
            503,
            "sidecar_unavailable",
            "No se pudo contactar el servicio de WhatsApp.",
            details={"detail": error.detail},
        ) from error
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="channel.webjs.unlinked",
        )
    )
    return {"state": "stopped"}
