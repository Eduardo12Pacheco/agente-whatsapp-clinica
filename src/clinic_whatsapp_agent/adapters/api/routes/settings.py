"""Settings (model, key, data), clock and user administration routes (D24)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.api.deps import (
    ApiContext,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    AdvanceClockRequest,
    ModelSettingsRequest,
    OpenAIKeyRequest,
    SeedRequest,
    appointment_payload,
    conversation_payload,
    iso,
    patient_payload,
)
from clinic_whatsapp_agent.adapters.persistence.seed import seed as load_seed
from clinic_whatsapp_agent.adapters.secrets import FileSecretStore
from clinic_whatsapp_agent.application.dto import AuditEvent

__all__ = ["router"]

router = APIRouter(tags=["settings"])
_admin = require_roles("admin")


async def _payload(context: ApiContext) -> dict[str, Any]:
    settings = context.container.settings
    values = await context.settings_values()
    store = FileSecretStore(settings.secrets_path)
    return {
        "model": {
            **values,
            "openai_key_configured": store.has("openai_api_key"),
            "status": context.model_health,
        },
        "channels": {
            "simulator": {"enabled": True, "state": "ready"},
            "webjs": {
                "enabled": settings.webjs_enabled,
                "state": "enabled" if settings.webjs_enabled else "disabled",
            },
        },
        "clock": {"mode": settings.clock, "now": iso(context.now())},
        "demo": settings.synthetic_data,
        "data": {"configured": True, "name": settings.home.name},
        "about": {
            "version": __version__,
            "python": "3.12",
            "data_dir": settings.home.name,
        },
    }


@router.get("/settings")
async def get_settings(
    request: Request,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Return non-secret settings for the Ajustes screen."""
    return await _payload(get_context(request))


@router.put("/settings/model")
async def put_model(
    request: Request,
    payload: ModelSettingsRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Persist model overrides and rebuild the runtime adapters."""
    context = get_context(request)
    settings = context.container.settings
    update = payload.model_dump(exclude_none=True)
    if not update:
        raise ApiError(400, "empty_update", "No se envió ningún ajuste de modelo.")
    stored = {
        ("model_provider" if key == "provider" else key): value for key, value in update.items()
    }
    values = await context.settings_values()
    embed_changed = any(
        key in stored and stored[key] != values.get(key)
        for key in ("embed_provider", "embed_model", "ollama_url")
    )
    for field, value in stored.items():
        setattr(settings, field, value)
    await context.container.settings_store.set_many(
        stored, updated_by=auth.user.id, now=context.now()
    )
    embedder = None
    if embed_changed:
        from clinic_whatsapp_agent.bootstrap import build_embedder  # noqa: PLC0415

        embedder = build_embedder(settings)
    await context.container.swap_model(embedder=embedder)
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="settings.changed",
            details={"keys": sorted(update)},
        )
    )
    return await _payload(context)


@router.put("/settings/openai-key")
async def put_openai_key(
    request: Request,
    payload: OpenAIKeyRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, bool]:
    """Store the OpenAI key write-only (never returned or logged)."""
    context = get_context(request)
    store = FileSecretStore(context.container.settings.secrets_path)
    store.set("openai_api_key", payload.api_key)
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="settings.changed",
            details={"keys": ["openai_api_key"]},
        )
    )
    return {"configured": True}


@router.post("/settings/model/test")
async def probe_model(
    request: Request,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Ping the configured chat model without raising to the caller."""
    context = get_context(request)
    started = time.monotonic()
    try:
        health = await context.container.deps.chat_model.health()
        latency = (time.monotonic() - started) * 1000.0
        context.model_health = {
            "ok": health.ok,
            "provider": health.provider,
            "model": health.model,
            "reachable": health.reachable,
            "model_present": health.model_present,
            "detail": health.detail,
            "latency_ms": round(latency, 2),
        }
        return {
            "ok": health.ok,
            "latency_ms": round(latency, 2),
            "detail": health.detail,
        }
    except Exception as error:  # pragma: no cover - defensive
        latency = (time.monotonic() - started) * 1000.0
        return {"ok": False, "latency_ms": round(latency, 2), "detail": str(error)}


@router.post("/settings/data/seed")
async def seed_data(
    request: Request,
    payload: SeedRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Load (or reset) the deterministic demo dataset."""
    context = get_context(request)
    report = await asyncio.to_thread(
        load_seed, context.container.session_factory, reset=payload.reset
    )
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="seed.loaded",
            details={"reset": payload.reset, "inserted_rows": report.inserted_rows},
        )
    )
    return {
        "counts": {
            "branches": report.branches,
            "practitioners": report.practitioners,
            "services": report.services,
            "patients": report.patients,
            "minors": report.minors,
            "clinical_records": report.clinical_records,
            "appointments": report.appointments,
            "reminders": report.reminders,
            "appointment_changes": report.appointment_changes,
        },
        "inserted_rows": report.inserted_rows,
        "reset": report.reset,
    }


@router.post("/settings/data/export")
async def export_data(
    request: Request,
    auth: AuthenticatedUser = Depends(_admin),
) -> JSONResponse:
    """Export P0-P2 business data as a JSON download (never P3)."""
    context = get_context(request)
    patients = await context.container.deps.patients.search("", limit=1000)
    appointments: list[dict[str, Any]] = []
    conversations: list[dict[str, Any]] = []
    conversation_rows = await context.container.deps.conversations.list(limit=500)
    for conversation in conversation_rows:
        conversations.append(conversation_payload(conversation))
    for patient in patients:
        rows = await context.container.deps.appointments.list_for_patient(
            patient.id, include_past=True
        )
        appointments.extend(appointment_payload(item, patient=patient) for item in rows)
    payload = {
        "schema": "clinic-wa.export/v1",
        "exported_at": iso(context.now()),
        "exported_by": auth.user.id,
        "patients": [patient_payload(item) for item in patients],
        "appointments": appointments,
        "conversations": conversations,
    }
    return JSONResponse(
        payload,
        headers={"Content-Disposition": 'attachment; filename="clinic-wa-export.json"'},
    )


# --------------------------------------------------------------------- clock


@router.get("/clock")
async def get_clock(
    request: Request,
    _auth: AuthenticatedUser = Depends(require_roles("recepcion", "clinician", "admin")),
) -> dict[str, Any]:
    """Return the active clock mode and current instant."""
    context = get_context(request)
    return {"mode": context.container.settings.clock, "now": iso(context.now())}


@router.post("/clock/advance")
async def advance_clock(
    request: Request,
    payload: AdvanceClockRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Advance the in-process demo/frozen clock by a number of minutes."""
    context = get_context(request)
    minutes = payload.minutes
    advance = getattr(context.container.clock, "advance", None)
    if not callable(advance):
        raise ApiError(400, "clock_not_adjustable", "El reloj activo no se puede ajustar.")
    from datetime import timedelta  # noqa: PLC0415

    advance(timedelta(minutes=minutes))
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="clock.advanced",
            details={"minutes": minutes},
        )
    )
    await context.container.events.publish(
        "clock.changed", {"mode": context.container.settings.clock, "now": iso(context.now())}
    )
    return {"mode": context.container.settings.clock, "now": iso(context.now())}


@router.post("/clock/reset")
async def reset_clock(
    request: Request,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Reset a demo clock to its anchor (no-op for a frozen clock)."""
    context = get_context(request)
    reset = getattr(context.container.clock, "reset", None)
    if not callable(reset):
        raise ApiError(400, "clock_not_adjustable", "El reloj activo no se puede restablecer.")
    reset()
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="clock.advanced",
            details={"reset": True},
        )
    )
    await context.container.events.publish(
        "clock.changed", {"mode": context.container.settings.clock, "now": iso(context.now())}
    )
    return {"mode": context.container.settings.clock, "now": iso(context.now())}
