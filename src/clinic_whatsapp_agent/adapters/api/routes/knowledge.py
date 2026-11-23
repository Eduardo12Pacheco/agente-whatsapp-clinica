"""Operator and public knowledge search routes (S84/D24)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.schemas import KnowledgeSearchRequest

__all__ = ["router"]

router = APIRouter(tags=["knowledge"])
_any_role = require_roles(*ALL_ROLES)


def _chunk_payload(chunk: Any) -> dict[str, Any]:
    return {
        "id": chunk.id,
        "doc_id": chunk.doc_id,
        "title": chunk.title,
        "heading": chunk.heading,
        "text": chunk.text,
        "classification": chunk.classification,
        "score": chunk.score,
    }


@router.post("/knowledge/search")
async def search(
    request: Request,
    payload: KnowledgeSearchRequest,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Search the patient index or the operator index (public + internal)."""
    context = get_context(request)
    result = (
        await context.container.knowledge.search_operator(payload.q, k=payload.k)
        if payload.scope == "operator"
        else await context.container.knowledge.search_public(payload.q, k=payload.k)
    )
    return {
        "scope": payload.scope,
        "query": payload.q,
        "confidence": result.confidence,
        "mode": result.mode,
        "chunks": [_chunk_payload(chunk) for chunk in result.chunks],
    }
