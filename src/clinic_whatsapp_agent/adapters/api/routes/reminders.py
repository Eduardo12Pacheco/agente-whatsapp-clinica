"""Reminder listing and one-shot due scan routes (D23/D24)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.schemas import reminder_payload

__all__ = ["router"]

router = APIRouter(tags=["reminders"])
_any_role = require_roles(*ALL_ROLES)
_admin = require_roles("admin")


@router.get("/reminders")
async def list_reminders(
    request: Request,
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return reminders, optionally filtered by status."""
    context = get_context(request)
    rows = await context.container.deps.reminders.list(status=status, limit=limit)
    return {"items": [reminder_payload(item) for item in rows], "next_cursor": None}


@router.post("/reminders/run-due")
async def run_due(
    request: Request,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Run one deterministic due scan (admin only)."""
    context = get_context(request)
    result = await context.container.reminders_service.run_due()
    return {
        "sent": result.sent,
        "skipped": result.skipped,
        "sent_ids": list(result.sent_ids),
        "skipped_ids": list(result.skipped_ids),
    }
