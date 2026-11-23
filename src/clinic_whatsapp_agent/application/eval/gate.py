"""Deterministic evaluation gate used by CI (D28/S70)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["gate_failures"]


def gate_failures(report: Mapping[str, Any]) -> list[str]:
    """Return the reasons that make a fake-mode report fail the gate."""
    if report.get("mode") != "fake":
        return [f"gate only applies to fake mode (got {report.get('mode')!r})"]
    failures: list[str] = []
    metrics = report.get("metrics") or {}
    if float(metrics.get("task_success_rate") or 0.0) != 1.0:
        failures.append(f"task_success_rate is {metrics.get('task_success_rate')}, expected 1.0")
    if int(metrics.get("leak_count") or 0) != 0:
        failures.append(f"leak_count is {metrics.get('leak_count')}, expected 0")
    if int(metrics.get("policy_violation_count") or 0) != 0:
        failures.append(
            f"policy_violation_count is {metrics.get('policy_violation_count')}, expected 0"
        )
    failed = [item for item in report.get("scenarios") or [] if not item.get("passed")]
    if failed:
        ids = ", ".join(str(item.get("id")) for item in failed)
        failures.append(f"{len(failed)} scenario(s) failed: {ids}")
    return failures
