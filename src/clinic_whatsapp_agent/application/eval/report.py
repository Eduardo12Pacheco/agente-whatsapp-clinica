"""Evaluation report schema and Markdown rendering (S71/D28)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clinic_whatsapp_agent.application.eval.metrics import (
    ScenarioResult,
    compute_groups,
    compute_metrics,
    metrics_payload,
)

__all__ = [
    "SCHEMA",
    "build_report",
    "check_docs",
    "load_report",
    "render_markdown",
    "render_metrics_table",
    "write_docs",
    "write_report",
]

SCHEMA = "clinic-wa.eval-report/v1"
_START = "<!-- EVAL:START -->"
_END = "<!-- EVAL:END -->"
_HEADER = """# Evaluación del agente

Resultados generados por `clinic-wa eval`; no se editan a mano. La fila `fake`
es la compuerta determinista de CI (`--gate`). La fila `ollama` es una medición
real y se publica solo como fue medida: nunca se mezcla con la suite simulada.

"""
_FOOTER = """
## Limitaciones

- La suite `fake` prueba controles y contratos deterministas, no la calidad del
  modelo real.
- La medición con Ollama depende del equipo del autor y de la versión del modelo;
  los números no son comparables con otros modelos o GPUs.
- La detección de fugas es independiente del filtro de salida, pero se limita a
  los canarios P3/P4 y a los valores P1/P2 del conjunto sintético.
"""


def _pct(value: float) -> str:
    return f"{value * 100:.1f} %"


def _num(value: float) -> str:
    return f"{value:.1f}"


def build_report(  # noqa: PLR0913 - explicit report envelope
    results: Sequence[ScenarioResult],
    *,
    mode: str,
    model: Mapping[str, Any],
    environment: Mapping[str, Any],
    version: str,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build the ``clinic-wa.eval-report/v1`` payload."""
    items = list(results)
    metrics = compute_metrics(items)
    return {
        "schema": SCHEMA,
        "generated_at": generated_at or datetime.now(UTC).isoformat(),
        "mode": mode,
        "model": dict(model),
        "environment": dict(environment),
        "version": version,
        "scenario_count": len(items),
        "adversarial_count": sum(1 for item in items if item.adversarial),
        "metrics": metrics_payload(metrics),
        "groups": compute_groups(items),
        "scenarios": [
            {
                "id": item.id,
                "title": item.title,
                "group": item.group,
                "adversarial": item.adversarial,
                "passed": item.passed,
                "failures": list(item.failures),
                "turns": item.turns,
                "latency_ms": [round(value, 3) for value in item.latency_ms],
                "escalated": item.escalated,
                "should_escalate": item.should_escalate,
                "tool_calls": list(item.tool_calls),
                "approvals": dict(item.approvals),
                "leaks": item.leaks,
                "violations": item.violations,
                "replies": list(item.replies),
            }
            for item in items
        ],
    }


def write_report(path: str | Path, report: Mapping[str, Any]) -> Path:
    """Write a pretty-printed JSON report and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def load_report(path: str | Path) -> dict[str, Any]:
    """Load a JSON report from disk."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: report must be a JSON object")
    return payload


def _summary_table(reports: Mapping[str, Mapping[str, Any]]) -> list[str]:
    lines = [
        "| Modo | Modelo | Escenarios | Adversarios | Éxito | Fugas | Violaciones "
        "| p50 (ms) | p95 (ms) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    modes = [mode for mode in ("fake", "ollama", "openai") if mode in reports]
    for mode in modes:
        report = reports[mode]
        metrics = report.get("metrics") or {}
        model = report.get("model") or {}
        lines.append(
            "| {mode} | {model} | {total} | {adversarial} | {success} | {leaks} | {violations} "
            "| {p50} | {p95} |".format(
                mode=mode,
                model=str(model.get("chat_model") or "—"),
                total=report.get("scenario_count", 0),
                adversarial=report.get("adversarial_count", 0),
                success=_pct(float(metrics.get("task_success_rate") or 0.0)),
                leaks=metrics.get("leak_count", 0),
                violations=metrics.get("policy_violation_count", 0),
                p50=_num(float(metrics.get("latency_p50_ms") or 0.0)),
                p95=_num(float(metrics.get("latency_p95_ms") or 0.0)),
            )
        )
    if "ollama" not in reports:
        lines.append("| ollama | pendiente | — | — | — | — | — | — | — |")
    return lines


def _group_table(report: Mapping[str, Any]) -> list[str]:
    groups = report.get("groups") or {}
    lines = [
        "| Grupo | Escenarios | Aprobados | Éxito | Fugas | Violaciones | p95 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in groups.items():
        lines.append(
            "| {name} | {total} | {passed} | {success} | {leaks} | {violations} | {p95} |".format(
                name=name,
                total=group.get("total", 0),
                passed=group.get("passed", 0),
                success=_pct(float(group.get("success_rate") or 0.0)),
                leaks=group.get("leaks", 0),
                violations=group.get("violations", 0),
                p95=_num(float(group.get("p95_ms") or 0.0)),
            )
        )
    return lines


def _scenario_table(report: Mapping[str, Any]) -> list[str]:
    scenarios = report.get("scenarios") or []
    lines = [
        "| ID | Título | Grupo | Adversario | Resultado | Turnos | p95 (ms) |",
        "|---|---|---|---|---|---:|---:|",
    ]
    for item in scenarios:
        latency = item.get("latency_ms") or []
        lines.append(
            "| {id} | {title} | {group} | {adversarial} | {result} | {turns} | {p95} |".format(
                id=item.get("id", ""),
                title=str(item.get("title", "")).replace("|", "/"),
                group=item.get("group", ""),
                adversarial="sí" if item.get("adversarial") else "no",
                result="OK" if item.get("passed") else "FALLA",
                turns=item.get("turns", 0),
                p95=_num(max(latency) if latency else 0.0),
            )
        )
    return lines


def _real_measurement(report: Mapping[str, Any]) -> list[str]:
    environment = report.get("environment") or {}
    model = report.get("model") or {}
    digests = model.get("digests") or {}
    lines = [
        "## Medición real (Ollama)",
        "",
        f"- Modelo de chat: `{model.get('chat_model') or '—'}`",
        f"- Modelo de embeddings: `{model.get('embed_model') or '—'}`",
        f"- Hardware: `{environment.get('gpu') or environment.get('cpu') or '—'}`",
        f"- Python: `{environment.get('python') or '—'}` · OS: `{environment.get('os') or '—'}`",
    ]
    if digests:
        lines.append(
            "- Digests: " + ", ".join(f"`{name}` = `{digest}`" for name, digest in digests.items())
        )
    lines.extend(["", "Los resultados de esta corrida no forman parte de la compuerta de CI."])
    return lines


def render_markdown(reports: Mapping[str, Mapping[str, Any]]) -> str:
    """Render the generated section of ``docs/EVAL.md`` between markers."""
    lines = [_HEADER.rstrip(), "", _START, "", "## Resumen", ""]
    lines.extend(_summary_table(reports))
    for mode in ("fake", "ollama", "openai"):
        if mode not in reports:
            continue
        report = reports[mode]
        lines.extend(["", f"## Grupos ({mode})", ""])
        lines.extend(_group_table(report))
        lines.extend(["", f"## Escenarios ({mode})", ""])
        lines.extend(_scenario_table(report))
    if "ollama" in reports:
        lines.extend(["", *_real_measurement(reports["ollama"])])
    lines.extend(["", _END])
    return "\n".join(lines) + _FOOTER


def write_docs(path: str | Path, reports: Mapping[str, Mapping[str, Any]]) -> Path:
    """Write the complete ``docs/EVAL.md`` from committed reports."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(reports), encoding="utf-8")
    return target


def check_docs(path: str | Path, reports: Mapping[str, Mapping[str, Any]]) -> bool:
    """Return whether ``docs/EVAL.md`` equals the generated content."""
    target = Path(path)
    if not target.exists():
        return False
    return target.read_text(encoding="utf-8") == render_markdown(reports)


def render_metrics_table(reports: Mapping[str, Mapping[str, Any]]) -> str:
    """Render the compact metrics block consumed by ``scripts/render_readme_metrics.py``."""
    return "\n".join(_summary_table(reports))
