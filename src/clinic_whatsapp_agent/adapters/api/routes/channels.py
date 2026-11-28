"""Simulator channel routes: personas, scenarios, media presets and messages (D19)."""

from __future__ import annotations

import random
from importlib.resources import files
from typing import Any

import yaml
from fastapi import APIRouter, Depends, Request, Response

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    SimulatorMessageRequest,
    approval_payload,
    conversation_payload,
    event_payload,
    iso,
)
from clinic_whatsapp_agent.adapters.channels.simulator import (
    chat_id_for_phone,
    simulator_attachment,
)
from clinic_whatsapp_agent.adapters.media.presets import load_media_presets
from clinic_whatsapp_agent.application.demo_scenarios import (
    DemoScenario,
    load_demo_scenarios,
    scenario_by_id,
)
from clinic_whatsapp_agent.application.dto import AuditEvent, InboundMessage
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.text import digits_only

__all__ = ["router"]

router = APIRouter(tags=["channels"])
_any_role = require_roles(*ALL_ROLES)
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_NEW_PHONE_RNG = random.Random()  # noqa: S311 - synthetic demo numbers only


def _load_yaml(name: str) -> dict[str, Any]:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath(name)
    payload = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
    return payload if isinstance(payload, dict) else {}


async def _apply_scenario_min_clock(context: Any, scenario: DemoScenario) -> None:
    """Advance a demo clock to ``min_clock`` before the conversation starts (A2).

    Only ``CLINIC_CLOCK=demo`` is adjustable: frozen/system clocks and an
    already-later demo clock are left untouched (the clock never moves back).
    """
    if scenario.min_clock is None or context.container.settings.clock != "demo":
        return
    clock = context.container.clock
    now_local = clock.local_now()
    target = scenario.min_clock.replace(tzinfo=now_local.tzinfo)
    if target <= now_local:
        return
    advance = getattr(clock, "advance", None)
    if not callable(advance):
        return
    advance(target - now_local)
    now = clock.now()
    await context.container.deps.audit.append(
        AuditEvent(
            ts=now,
            actor_type="system",
            actor_id="simulator",
            event="clock.advanced",
            details={
                "reason": "scenario_min_clock",
                "scenario_id": scenario.id,
                "min_clock": scenario.min_clock.isoformat(timespec="minutes"),
            },
        )
    )
    await context.container.events.publish(
        "clock.changed",
        {"mode": context.container.settings.clock, "now": iso(now)},
    )


@router.get("/channels/simulator/personas")
async def personas(
    request: Request,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return the nine demo personas plus a fresh-number "Paciente nuevo"."""
    context = get_context(request)
    entries = _load_yaml("personas.yaml").get("personas") or []
    items: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        patient = await context.container.deps.patients.get(str(entry["id"]))
        if patient is None:
            continue
        items.append(
            {
                "id": patient.id,
                "name": patient.full_name,
                "phone": patient.phone,
                "branch": patient.preferred_branch,
            }
        )
    items.append(
        {
            "id": "new",
            "name": "Paciente nuevo",
            "phone": f"+593 99 000 2{_NEW_PHONE_RNG.randint(100, 999):03d}",
            "branch": "URD",
        }
    )
    return {"items": items}


@router.get("/channels/simulator/scenarios")
async def scenarios(_auth: AuthenticatedUser = Depends(_any_role)) -> dict[str, Any]:
    """Return the scripted demo scenarios shown in the simulator card."""
    items: list[dict[str, Any]] = []
    for scenario in load_demo_scenarios().values():
        payload = scenario.model_dump(mode="json", exclude_none=True)
        if scenario.min_clock is not None:
            payload["min_clock"] = scenario.min_clock.isoformat(timespec="minutes")
        items.append(payload)
    return {"items": items}


@router.get("/channels/simulator/media-presets")
async def media_presets(_auth: AuthenticatedUser = Depends(_any_role)) -> dict[str, Any]:
    """Return the synthetic voice, file and location presets."""
    presets = load_media_presets()
    return {
        "voice": [
            {
                "id": item.id,
                "label": item.label,
                "transcript": item.transcript,
                "seconds": item.seconds,
            }
            for item in presets.voice.values()
        ],
        "files": [
            {
                "id": item.id,
                "kind": item.kind,
                "label": item.label,
                "mimetype": item.mimetype,
                "size": item.size,
            }
            for item in presets.files.values()
        ],
        "location": [
            {
                "id": item.id,
                "label": item.label,
                "latitude": item.latitude,
                "longitude": item.longitude,
            }
            for item in presets.location.values()
        ],
    }


@router.post("/channels/simulator/messages")
async def simulator_message(
    request: Request,
    payload: SimulatorMessageRequest,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Run one simulator message through the real conversation pipeline."""
    context = get_context(request)
    if payload.text is None and payload.attachment is None and payload.quick_reply is None:
        raise ApiError(
            400,
            "empty_message",
            "El mensaje debe incluir texto, una respuesta rápida o un adjunto.",
        )
    kind = "text"
    media: dict[str, Any] | None = None
    location: dict[str, Any] | None = None
    if payload.attachment is not None:
        try:
            resolved = simulator_attachment(payload.attachment.kind, payload.attachment.preset_id)
        except (KeyError, ValueError) as error:
            raise ApiError(400, "unknown_preset", str(error)) from error
        kind = str(resolved["kind"])
        media = resolved.get("media")
        location = resolved.get("location")
    text = payload.text
    if text is None and payload.quick_reply is not None:
        text = payload.quick_reply
    chat_id = chat_id_for_phone(payload.phone)
    scenario = scenario_by_id(payload.scenario_id)
    if scenario is not None and scenario.min_clock is not None:
        existing = await context.container.deps.conversations.get_by_chat("simulator", chat_id)
        if existing is None:  # the first message of the conversation only
            await _apply_scenario_min_clock(context, scenario)
    now = context.now()
    message = InboundMessage(
        channel="simulator",
        external_chat_id=chat_id,
        external_message_id=payload.client_message_id or new_id("in", now, _ID_RNG),
        sender_id=digits_only(payload.phone),
        sender_phone=payload.phone,
        display_name=payload.name,
        text=text,
        kind=kind,  # type: ignore[arg-type]
        media=media,
        location=location,
        received_at=now,
        scenario_id=payload.scenario_id,
    )
    result = await context.container.conversation_service.handle_inbound(message)
    approval = result.approval
    if approval is None:
        pending = await context.container.deps.approvals.list(status="pending", limit=100)
        approval = next(
            (item for item in pending if item.conversation_id == result.conversation_id), None
        )
    conversation = await context.container.deps.conversations.get(result.conversation_id)
    patient = (
        await context.container.deps.patients.get(conversation.patient_id)
        if conversation is not None and conversation.patient_id
        else None
    )
    recent = await context.container.deps.conversations.list_messages(
        result.conversation_id, limit=10
    )
    outbound = [message for message in recent if message.direction == "out"]
    decision = outbound[-1].meta.get("decision") if outbound else None
    return {
        "conversation_id": result.conversation_id,
        "status": result.status,
        "duplicate": result.duplicate,
        "trace_id": result.trace_id,
        "decision": decision if isinstance(decision, dict) else None,
        "replies": [
            {
                "id": reply.idempotency_key,
                "text": reply.text,
                "quick_replies": list(reply.quick_replies),
                "created_at": iso(now),
            }
            for reply in result.replies
        ],
        "events": [event_payload(event) for event in result.events],
        "approval": approval_payload(approval) if approval is not None else None,
        "conversation": (
            conversation_payload(conversation, patient=patient)
            if conversation is not None
            else None
        ),
    }


@router.post("/channels/simulator/reset", status_code=204)
async def simulator_reset(
    request: Request,
    payload: dict[str, str],
    _auth: AuthenticatedUser = Depends(_any_role),
) -> Response:
    """Close and clear one simulated chat."""
    phone = payload.get("phone")
    if not phone:
        raise ApiError(400, "invalid_request", "Falta el teléfono de la conversación.")
    context = get_context(request)
    chat_id = chat_id_for_phone(phone)
    conversation = await context.container.deps.conversations.get_by_chat("simulator", chat_id)
    if conversation is not None and conversation.status.value != "closed":
        await context.container.deps.handoff_service.close(conversation.id)
    channel = context.container.channels.get("simulator")
    clear = getattr(channel, "clear", None)
    if callable(clear):
        clear(chat_id)
    return Response(status_code=204)
