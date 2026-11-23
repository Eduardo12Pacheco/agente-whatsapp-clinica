"""Approval inbox routes (S20/D24)."""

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
from clinic_whatsapp_agent.adapters.api.schemas import (
    RejectApprovalRequest,
    approval_payload,
    conversation_payload,
    event_payload,
)

__all__ = ["router"]

router = APIRouter(tags=["approvals"])
_any_role = require_roles(*ALL_ROLES)


@router.get("/approvals")
async def list_approvals(
    request: Request,
    status: str = Query(default="pending", pattern="^(pending|resolved)$"),
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return pending approvals sorted by expiry, or the resolved history."""
    context = get_context(request)
    if status == "pending":
        items = await context.container.approvals_service.list(status="pending")
        items = sorted(items, key=lambda item: item.expires_at or context.now())
    else:
        items = await context.container.deps.approvals.list(limit=200)
        items = [item for item in items if item.status != "pending"]
    return {"items": [approval_payload(item) for item in items], "next_cursor": None}


@router.post("/approvals/{approval_id}/approve")
async def approve(
    request: Request,
    approval_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Approve a pending high-risk call and resume its graph."""
    context = get_context(request)
    try:
        result = await context.container.approvals_service.approve(
            approval_id, decided_by=_auth.user.id
        )
    except KeyError as error:
        raise ApiError(404, "not_found", "No se encontró la aprobación.") from error
    except ValueError as error:
        raise ApiError(409, "approval_already_decided", str(error)) from error
    return await _decision_payload(context, approval_id, result)


@router.post("/approvals/{approval_id}/reject")
async def reject(
    request: Request,
    approval_id: str,
    payload: RejectApprovalRequest,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Reject a pending approval with a mandatory reason."""
    context = get_context(request)
    try:
        result = await context.container.approvals_service.reject(
            approval_id, decided_by=_auth.user.id, reason=payload.reason
        )
    except KeyError as error:
        raise ApiError(404, "not_found", "No se encontró la aprobación.") from error
    except ValueError as error:
        raise ApiError(409, "approval_already_decided", str(error)) from error
    return await _decision_payload(context, approval_id, result)


async def _decision_payload(context: Any, approval_id: str, result: Any) -> dict[str, Any]:
    approval = await context.container.approvals_service.resolve(approval_id)
    conversation = await context.container.deps.conversations.get(result.conversation_id)
    patient = (
        await context.container.deps.patients.get(conversation.patient_id)
        if conversation is not None and conversation.patient_id
        else None
    )
    return {
        "approval": approval_payload(approval) if approval is not None else None,
        "conversation": (
            conversation_payload(conversation, patient=patient)
            if conversation is not None
            else None
        ),
        "replies": [
            {
                "id": reply.idempotency_key,
                "text": reply.text,
                "quick_replies": list(reply.quick_replies),
            }
            for reply in result.replies
        ],
        "events": [event_payload(event) for event in result.events],
        "status": result.status,
    }
