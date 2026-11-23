"""Graph trace list and detail routes (S57/D24)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import trace_payload

__all__ = ["router"]

router = APIRouter(tags=["traces"])
_any_role = require_roles(*ALL_ROLES)


@router.get("/traces")
async def list_traces(
    request: Request,
    conversation_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return recent graph runs (payloads already redacted before storage)."""
    context = get_context(request)
    rows = await context.container.traces.list(conversation_id=conversation_id, limit=limit)
    return {"items": [trace_payload(item) for item in rows], "next_cursor": None}


@router.get("/traces/{run_id}")
async def get_trace(
    request: Request,
    run_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one trace with its node steps and policy decisions."""
    context = get_context(request)
    trace = await context.container.traces.get(run_id)
    if trace is None:
        raise ApiError(404, "not_found", "No se encontró la traza.")
    return trace_payload(trace)
