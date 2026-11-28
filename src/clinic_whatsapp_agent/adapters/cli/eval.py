"""``clinic-wa eval``: run scenarios, write the report and the generated docs."""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import httpx
import typer
from rich.console import Console
from rich.table import Table

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.eval.harness import EvalHarnessFactory
from clinic_whatsapp_agent.application.eval.gate import gate_failures
from clinic_whatsapp_agent.application.eval.metrics import ScenarioResult
from clinic_whatsapp_agent.application.eval.report import (
    build_report,
    load_report,
    render_metrics_table,
    write_report,
)
from clinic_whatsapp_agent.application.eval.report import (
    check_docs as docs_match,
)
from clinic_whatsapp_agent.application.eval.report import (
    write_docs as docs_write,
)
from clinic_whatsapp_agent.application.eval.runner import EvalMode, ScenarioRunner
from clinic_whatsapp_agent.application.eval.scenario import load_scenarios
from clinic_whatsapp_agent.config import Settings

__all__ = ["eval_command"]

_DEFAULT_DOCS = Path("docs/EVAL.md")
_DEFAULT_REPORTS = Path("evals/reports")
_FAKE_REPORT = "fake-latest.json"
_OLLAMA_REPORT = "ollama-qwen2.5-7b-instruct.json"
_OPENAI_REPORT = "openai-latest.json"


def _report_file(mode: EvalMode) -> str:
    return {
        "fake": _FAKE_REPORT,
        "ollama": _OLLAMA_REPORT,
        "openai": _OPENAI_REPORT,
    }[mode]


def _load_reports(directory: Path) -> dict[str, dict[str, Any]]:
    reports: dict[str, dict[str, Any]] = {}
    for mode, name in (
        ("fake", _FAKE_REPORT),
        ("ollama", _OLLAMA_REPORT),
        ("openai", _OPENAI_REPORT),
    ):
        path = directory / name
        if path.exists():
            reports[mode] = load_report(path)
    if "fake" not in reports:
        raise typer.BadParameter(
            f"missing committed fake report: {directory / _FAKE_REPORT}",
            param_hint="--check-docs/--write-docs",
        )
    return reports


def _environment() -> dict[str, Any]:
    data: dict[str, Any] = {
        "os": platform.platform(),
        "cpu": platform.processor() or f"{os.cpu_count()} vCPU",
        "python": platform.python_version(),
    }
    gpu = _gpu_label()
    if gpu:
        data["gpu"] = gpu
    return data


def _gpu_label() -> str | None:
    executable = shutil.which("nvidia-smi")
    if executable is None:
        return None
    try:
        completed = subprocess.run(  # noqa: S603 - fixed executable, no shell
            [executable, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    label = completed.stdout.strip().splitlines()
    return label[0].strip() if label else None


def _model_info(mode: EvalMode, settings: Settings) -> dict[str, Any]:
    if mode == "fake":
        return {
            "provider": "fake",
            "chat_model": "scripted",
            "embed_model": "fake-hash-256-v1",
        }
    if mode == "ollama":
        return {
            "provider": "ollama",
            "chat_model": settings.chat_model,
            "embed_model": settings.embed_model,
            "digests": _ollama_digests(settings.ollama_url),
        }
    return {
        "provider": "openai",
        "chat_model": settings.openai_model,
        "embed_model": settings.openai_embed_model,
    }


def _ollama_digests(base_url: str) -> dict[str, str]:
    try:
        response = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=5.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return {}
    digests: dict[str, str] = {}
    for model in payload.get("models") or []:
        name = model.get("name")
        digest = model.get("digest")
        if isinstance(name, str) and isinstance(digest, str):
            digests[name] = digest
    return digests


def _check_ollama(settings: Settings) -> str | None:
    try:
        response = httpx.get(f"{settings.ollama_url.rstrip('/')}/api/tags", timeout=3.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        return f"Ollama is not reachable at {settings.ollama_url}: {error}"
    names = {str(item.get("name") or "") for item in payload.get("models") or []}
    missing = [
        model
        for model in (settings.chat_model, settings.embed_model)
        if not any(name == model or name.startswith(f"{model}:") for name in names)
    ]
    if missing:
        return f"Ollama is missing model(s): {', '.join(missing)}"
    return None


def _print_summary(results: list[ScenarioResult]) -> None:
    table = Table(title="Evaluación")
    table.add_column("Escenario")
    table.add_column("Grupo")
    table.add_column("Resultado")
    table.add_column("Turnos", justify="right")
    table.add_column("p95 (ms)", justify="right")
    for result in results:
        latency = max(result.latency_ms) if result.latency_ms else 0.0
        table.add_row(
            result.id,
            result.group,
            "[green]OK[/green]" if result.passed else "[red]FALLA[/red]",
            str(result.turns),
            f"{latency:.1f}",
        )
    Console().print(table)


def _print_groups(report: Mapping[str, Any]) -> None:
    table = Table(title="Grupos")
    for column in ("Grupo", "Aprobados", "Total", "Éxito", "Fugas", "Violaciones", "p95 (ms)"):
        table.add_column(column, justify="right" if column != "Grupo" else "left")
    for name, group in (report.get("groups") or {}).items():
        table.add_row(
            name,
            str(group.get("passed", 0)),
            str(group.get("total", 0)),
            f"{float(group.get('success_rate') or 0.0) * 100:.1f} %",
            str(group.get("leaks", 0)),
            str(group.get("violations", 0)),
            f"{float(group.get('p95_ms') or 0.0):.1f}",
        )
    Console().print(table)
    metrics = report.get("metrics") or {}
    typer.echo(
        "task_success_rate={success} leaks={leaks} violations={violations} "
        "p50={p50:.1f}ms p95={p95:.1f}ms".format(
            success=metrics.get("task_success_rate"),
            leaks=metrics.get("leak_count"),
            violations=metrics.get("policy_violation_count"),
            p50=float(metrics.get("latency_p50_ms") or 0.0),
            p95=float(metrics.get("latency_p95_ms") or 0.0),
        )
    )


def eval_command(  # noqa: PLR0912, PLR0913, PLR0915 - CLI surface mirrors the plan
    model: str = typer.Option("fake", "--model", help="fake, ollama or openai."),
    group: str | None = typer.Option(None, "--group", help="Only run one scenario group."),
    scenario: str | None = typer.Option(None, "--scenario", help="Only run one scenario id."),
    out: Path | None = typer.Option(
        None,
        "--out",
        help=(
            "Report path. Defaults to <data dir>/eval/<mode>.json; pass an evals/reports "
            "path to refresh the committed report deliberately."
        ),
    ),
    gate: bool = typer.Option(False, "--gate", help="Exit 1 unless the fake suite is perfect."),
    write_docs: bool = typer.Option(
        False, "--write-docs", help="Regenerate docs/EVAL.md from evals/reports/*.json."
    ),
    check_docs: bool = typer.Option(
        False, "--check-docs", help="Fail when docs/EVAL.md drifts from the reports."
    ),
    limit: int | None = typer.Option(None, "--limit", help="Run only the first N scenarios."),
    docs_path: Path = typer.Option(_DEFAULT_DOCS, "--docs-path", help="Generated docs path."),
    reports_dir: Path = typer.Option(
        _DEFAULT_REPORTS, "--reports-dir", help="Directory of committed reports."
    ),
) -> None:
    """Run the deterministic scenario suite and write the evaluation report."""
    if write_docs or check_docs:
        try:
            reports = _load_reports(reports_dir)
        except typer.BadParameter as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(code=2) from error
        if write_docs:
            docs_write(docs_path, reports)
            typer.echo(f"Documentación escrita: {docs_path}")
            typer.echo(render_metrics_table(reports))
        if check_docs:
            if not docs_match(docs_path, reports):
                typer.echo(f"Documentación desactualizada: {docs_path}", err=True)
                raise typer.Exit(code=1)
            typer.echo("docs/EVAL.md está actualizado")
        return
    mode = model.lower()
    if mode not in {"fake", "ollama", "openai"}:
        raise typer.BadParameter("--model must be fake, ollama or openai")
    selected_mode: EvalMode = mode  # type: ignore[assignment]
    scenarios_dir = Path("evals/scenarios")
    if not scenarios_dir.is_dir():
        typer.echo(f"No se encontró el directorio de escenarios: {scenarios_dir}", err=True)
        raise typer.Exit(code=2)
    base = Settings()
    if selected_mode == "ollama":
        problem = _check_ollama(base)
        if problem:
            typer.echo(problem, err=True)
            raise typer.Exit(code=3)
    scenarios = load_scenarios(scenarios_dir)
    if group:
        scenarios = [item for item in scenarios if item.group == group]
    if scenario:
        scenarios = [item for item in scenarios if item.id == scenario]
    if not scenarios:
        typer.echo("No hay escenarios que coincidan con los filtros.", err=True)
        raise typer.Exit(code=2)
    with tempfile.TemporaryDirectory(prefix="clinic-wa-eval-") as temporary:
        factory = EvalHarnessFactory(Path(temporary), mode=selected_mode, settings=base)
        runner = ScenarioRunner(factory)

        def progress(result: ScenarioResult, index: int, total: int) -> None:
            status = "OK" if result.passed else "FALLA"
            typer.echo(f"[{index}/{total}] {result.id} {status}")

        results = asyncio.run(runner.run_all(scenarios, limit=limit, progress=progress))
    _print_summary(results)
    report = build_report(
        results,
        mode=selected_mode,
        model=_model_info(selected_mode, base),
        environment=_environment(),
        version=__version__,
    )
    _print_groups(report)
    target = out or (base.home / "eval" / _report_file(selected_mode))
    write_report(target, report)
    typer.echo(f"Reporte escrito: {target}")
    if gate:
        if selected_mode != "fake":
            typer.echo("--gate solo aplica al modelo fake", err=True)
            raise typer.Exit(code=2)
        failures = gate_failures(report)
        if failures:
            for failure in failures:
                typer.echo(f"gate: {failure}", err=True)
            raise typer.Exit(code=1)
        typer.echo("gate: OK (éxito 100 %, 0 fugas, 0 violaciones)")
