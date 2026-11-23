"""Audit log listing, chain verification and CSV export routes (S56/D24)."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import audit_payload

__all__ = ["router"]

router = APIRouter(tags=["audit"])
_any_role = require_roles(*ALL_ROLES)
_admin = require_roles("admin")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise ApiError(400, "invalid_time", "La fecha del filtro no es válida.") from error


async def _filtered(
    context: Any,
    *,
    actor: str | None,
    event: str | None,
    conversation_id: str | None,
    before_seq: int | None,
    limit: int,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[Any]:
    rows = await context.container.deps.audit.list(
        event=event,
        conversation_id=conversation_id,
        actor=actor,
        limit=limit,
        before_seq=before_seq,
    )
    if start is not None:
        rows = [item for item in rows if item.ts >= start]
    if end is not None:
        rows = [item for item in rows if item.ts <= end]
    return cast("list[Any]", rows)


@router.get("/audit")
async def list_audit(
    request: Request,
    actor: str | None = Query(default=None),
    event: str | None = Query(default=None),
    conversation_id: str | None = Query(default=None),
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return a page of audit entries (newest first) with filters."""
    context = get_context(request)
    before_seq = None
    if cursor:
        try:
            before_seq = int(cursor)
        except ValueError as error:
            raise ApiError(400, "invalid_cursor", "El cursor de auditoría no es válido.") from error
    rows = await _filtered(
        context,
        actor=actor,
        event=event,
        conversation_id=conversation_id,
        before_seq=before_seq,
        limit=limit,
        start=_parse_time(from_),
        end=_parse_time(to),
    )
    next_cursor = str(rows[-1].seq) if rows and len(rows) == limit else None
    return {"items": [audit_payload(item) for item in rows], "next_cursor": next_cursor}


@router.get("/audit/verify")
async def verify_audit(
    request: Request,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Recompute the hash chain and report the first broken sequence number."""
    context = get_context(request)
    status = await context.container.deps.audit.verify()
    return {
        "ok": status.ok,
        "count": status.count,
        "first_broken_seq": status.first_broken_seq,
        "reason": status.reason,
    }


@router.get("/audit/export.csv")
async def export_audit(
    request: Request,
    actor: str | None = Query(default=None),
    event: str | None = Query(default=None),
    conversation_id: str | None = Query(default=None),
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
    _auth: AuthenticatedUser = Depends(_admin),
) -> Response:
    """Export the filtered audit view as CSV (admin only)."""
    context = get_context(request)
    rows = await _filtered(
        context,
        actor=actor,
        event=event,
        conversation_id=conversation_id,
        before_seq=None,
        limit=10000,
        start=_parse_time(from_),
        end=_parse_time(to),
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "seq",
            "ts",
            "actor_type",
            "actor_id",
            "event",
            "conversation_id",
            "target",
            "details",
            "prev_hash",
            "hash",
        ]
    )
    for entry in reversed(rows):
        writer.writerow(
            [
                entry.seq,
                entry.ts.isoformat(),
                entry.actor_type,
                entry.actor_id,
                entry.event,
                entry.conversation_id or "",
                entry.target or "",
                entry.details,
                entry.prev_hash,
                entry.hash,
            ]
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="auditoria.csv"'},
    )
