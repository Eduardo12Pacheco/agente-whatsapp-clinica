"""Liveness and readiness probes (D24)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import text

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.api.deps import get_context
from clinic_whatsapp_agent.adapters.api.schemas import iso

__all__ = ["router"]

router = APIRouter(tags=["health"])


def _database_ok(engine: Any) -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@router.get("/health")
async def health() -> dict[str, object]:
    """Return liveness and the running version."""
    return {"status": "ok", "version": __version__}


@router.get("/ready")
async def ready(request: Request) -> dict[str, object]:
    """Return readiness checks for DB, checkpoints, knowledge and the model."""
    context = get_context(request)
    container = context.container
    database = await asyncio.to_thread(_database_ok, container.engine)
    checkpointer = Path(container.settings.checkpoints_path).exists()
    try:
        knowledge_stats = await container.knowledge.stats()
        knowledge = all(
            int(stats.get("chunks") or 0) > 0
            for stats in knowledge_stats.values()
            if isinstance(stats, dict)
        )
    except Exception:
        knowledge_stats = {}
        knowledge = False
    try:
        health = await container.deps.chat_model.health()
        model = health.ok
        model_payload: dict[str, Any] = {
            "ok": health.ok,
            "provider": health.provider,
            "model": health.model,
            "reachable": health.reachable,
            "model_present": health.model_present,
            "detail": health.detail,
        }
    except Exception as error:  # pragma: no cover - defensive
        model = False
        model_payload = {"ok": False, "detail": str(error)}
    checks = {
        "db": database,
        "checkpoints": checkpointer,
        "knowledge": knowledge,
        "model": model,
    }
    return {
        "ready": all((database, checkpointer, knowledge)),
        "checks": checks,
        "model": model_payload,
        "knowledge": knowledge_stats,
        "now": iso(context.now()),
    }
