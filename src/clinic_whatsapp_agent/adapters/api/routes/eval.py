"""Evaluation routes: scenario catalog, reports and background runs (S71/D24)."""

from __future__ import annotations

import asyncio
import json
import os
import platform
import random
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fastapi import APIRouter, Depends, Request

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.api.deps import (
    ALL_ROLES,
    ApiContext,
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import EvalRunRequest
from clinic_whatsapp_agent.adapters.eval.harness import EvalHarnessFactory
from clinic_whatsapp_agent.application.dto import EvalRun
from clinic_whatsapp_agent.application.eval.report import build_report, write_report
from clinic_whatsapp_agent.application.eval.runner import EvalMode, ScenarioRunner
from clinic_whatsapp_agent.application.eval.scenario import load_scenarios
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["router"]

router = APIRouter(tags=["eval"])
_any_role = require_roles(*ALL_ROLES)
_admin = require_roles("admin")
_SCENARIO_DIR = Path("evals/scenarios")
_COMMITTED_REPORTS = Path("evals/reports")
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets


def _load_all_scenarios() -> list[Any]:
    if not _SCENARIO_DIR.is_dir():
        return []
    try:
        return load_scenarios(_SCENARIO_DIR)
    except (ValueError, FileNotFoundError):
        return []


def _report_summary(report: dict[str, Any], *, report_id: str, source: str) -> dict[str, Any]:
    return {
        "id": report_id,
        "source": source,
        "mode": report.get("mode"),
        "generated_at": report.get("generated_at"),
        "scenario_count": report.get("scenario_count", 0),
        "adversarial_count": report.get("adversarial_count", 0),
        "metrics": report.get("metrics") or {},
        "model": report.get("model") or {},
    }


@router.get("/eval/scenarios")
async def eval_scenarios(
    request: Request,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return the scenario catalog (metadata only)."""
    del request
    scenarios = _load_all_scenarios()
    return {
        "items": [
            {
                "id": item.id,
                "title": item.title,
                "group": item.group,
                "adversarial": item.adversarial,
                "should_escalate": item.should_escalate,
                "turns": len(item.turns),
            }
            for item in scenarios
        ]
    }


@router.get("/eval/reports")
async def eval_reports(
    request: Request,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """List committed reports plus the local runs stored under the data dir."""
    context = get_context(request)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    if _COMMITTED_REPORTS.is_dir():
        for path in sorted(_COMMITTED_REPORTS.glob("*.json")):
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            items.append(_report_summary(report, report_id=path.stem, source="committed"))
            seen.add(path.stem)
    local_dir = Path(context.container.settings.eval_dir)
    if local_dir.is_dir():
        for path in sorted(local_dir.glob("*.json"), reverse=True):
            if path.stem in seen:
                continue
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            items.append(_report_summary(report, report_id=path.stem, source="local"))
    return {"items": items, "next_cursor": None}


@router.get("/eval/reports/{report_id}")
async def eval_report(
    request: Request,
    report_id: str,
    _auth: AuthenticatedUser = Depends(_any_role),
) -> dict[str, Any]:
    """Return one report by id (local run first, then the committed reports)."""
    context = get_context(request)
    safe = Path(report_id).name
    candidates = [
        Path(context.container.settings.eval_dir) / f"{safe}.json",
        _COMMITTED_REPORTS / f"{safe}.json",
    ]
    for path in candidates:
        if path.is_file():
            try:
                return cast("dict[str, Any]", json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as error:
                raise ApiError(500, "invalid_report", "El reporte no se pudo leer.") from error
    raise ApiError(404, "not_found", "No se encontró el reporte de evaluación.")


@router.post("/eval/run")
async def run_eval(
    request: Request,
    payload: EvalRunRequest,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, str]:
    """Start one evaluation in the background and return its run id."""
    context = get_context(request)
    scenarios = _load_all_scenarios()
    if payload.group:
        scenarios = [item for item in scenarios if item.group == payload.group]
    if not scenarios:
        raise ApiError(400, "no_scenarios", "No hay escenarios que coincidan con el filtro.")
    provider = context.container.settings.model_provider
    mode: EvalMode = "fake" if payload.mode == "fake" else provider
    run_id = new_id("eval", context.now(), _ID_RNG)
    task = asyncio.create_task(
        _run_evaluation(
            context,
            run_id=run_id,
            mode=mode,
            scenarios=scenarios,
            group=payload.group,
        )
    )
    context.eval_tasks.add(task)
    task.add_done_callback(context.eval_tasks.discard)
    return {"run_id": run_id}


async def _run_evaluation(
    context: ApiContext,
    *,
    run_id: str,
    mode: EvalMode,
    scenarios: list[Any],
    group: str | None,
) -> None:
    bus = context.container.events
    loop = asyncio.get_running_loop()
    progress_tasks: list[asyncio.Task[int]] = []

    def progress(result: Any, index: int, total: int) -> None:
        progress_tasks.append(
            loop.create_task(
                bus.publish(
                    "eval.progress",
                    {
                        "run_id": run_id,
                        "done": index,
                        "total": total,
                        "scenario_id": result.id,
                        "passed": result.passed,
                    },
                )
            )
        )

    workspace = tempfile.mkdtemp(prefix="clinic-wa-api-eval-")
    try:
        factory = EvalHarnessFactory(
            Path(workspace), mode=mode, settings=context.container.settings
        )
        runner = ScenarioRunner(factory)
        results = await runner.run_all(scenarios, progress=progress)
        if progress_tasks:
            await asyncio.gather(*progress_tasks)
        report = build_report(
            results,
            mode=mode,
            model=_model_info(mode, context),
            environment=_environment(),
            version=__version__,
        )
        target = Path(context.container.settings.eval_dir) / f"{run_id}.json"
        write_report(target, report)
        await context.container.eval_runs.save(
            EvalRun(
                id=run_id,
                started_at=datetime.now(UTC),
                mode=mode,
                model=_model_name(mode, context),
                summary=dict(report.get("metrics") or {}),
                report_path=str(target),
            )
        )
        await bus.publish(
            "eval.progress",
            {
                "run_id": run_id,
                "done": len(results),
                "total": len(results),
                "status": "completed",
                "group": group,
                "report_id": run_id,
            },
        )
    except Exception as error:  # pragma: no cover - background failure path
        await bus.publish(
            "eval.progress",
            {
                "run_id": run_id,
                "status": "failed",
                "detail": type(error).__name__,
            },
        )
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def _model_name(mode: EvalMode, context: ApiContext) -> str:
    settings = context.container.settings
    if mode == "fake":
        return "scripted"
    if mode == "ollama":
        return settings.chat_model
    return settings.openai_model


def _model_info(mode: EvalMode, context: ApiContext) -> dict[str, Any]:
    settings = context.container.settings
    if mode == "fake":
        return {"provider": "fake", "chat_model": "scripted", "embed_model": "fake-hash-256-v1"}
    if mode == "ollama":
        return {
            "provider": "ollama",
            "chat_model": settings.chat_model,
            "embed_model": settings.embed_model,
        }
    return {
        "provider": "openai",
        "chat_model": settings.openai_model,
        "embed_model": settings.openai_embed_model,
    }


def _environment() -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "cpu": platform.processor() or f"{os.cpu_count()} vCPU",
        "python": platform.python_version(),
    }
