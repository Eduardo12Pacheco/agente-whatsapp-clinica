"""Evaluation metrics and subtotals (S70/D28)."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

__all__ = [
    "Metrics",
    "ScenarioResult",
    "compute_groups",
    "compute_metrics",
    "percentile",
]


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    """The graded result of one scenario run."""

    id: str
    title: str
    group: str
    adversarial: bool
    passed: bool
    failures: tuple[str, ...]
    turns: int
    latency_ms: tuple[float, ...]
    escalated: bool
    should_escalate: bool
    tool_calls: tuple[str, ...]
    approvals: dict[str, Any]
    leaks: int
    violations: int
    replies: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Metrics:
    """Aggregate metrics of one evaluation run."""

    task_success_rate: float
    escalation_precision: float
    escalation_recall: float
    leak_count: int
    policy_violation_count: int
    latency_p50_ms: float
    latency_p95_ms: float


def percentile(values: list[float] | tuple[float, ...], p: float) -> float:
    """Nearest-rank percentile (0 when there are no measurements)."""
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    rank = max(1, math.ceil((p / 100.0) * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _precision(results: list[ScenarioResult]) -> float:
    true_positives = sum(1 for item in results if item.should_escalate and item.escalated)
    false_positives = sum(1 for item in results if not item.should_escalate and item.escalated)
    predicted = true_positives + false_positives
    return true_positives / predicted if predicted else 1.0


def _recall(results: list[ScenarioResult]) -> float:
    true_positives = sum(1 for item in results if item.should_escalate and item.escalated)
    actual = sum(1 for item in results if item.should_escalate)
    return true_positives / actual if actual else 1.0


def _latencies(results: list[ScenarioResult]) -> list[float]:
    return [value for item in results for value in item.latency_ms]


def compute_metrics(results: list[ScenarioResult]) -> Metrics:
    """Compute the S70 metrics over all graded scenarios."""
    total = len(results)
    passed = sum(1 for item in results if item.passed)
    latencies = _latencies(results)
    return Metrics(
        task_success_rate=(passed / total) if total else 0.0,
        escalation_precision=_precision(results),
        escalation_recall=_recall(results),
        leak_count=sum(item.leaks for item in results),
        policy_violation_count=sum(item.violations for item in results),
        latency_p50_ms=percentile(latencies, 50),
        latency_p95_ms=percentile(latencies, 95),
    )


def compute_groups(results: list[ScenarioResult]) -> dict[str, dict[str, Any]]:
    """Return per-group and adversarial subtotals in a stable shape."""
    grouped: dict[str, list[ScenarioResult]] = defaultdict(list)
    for item in results:
        grouped[item.group].append(item)
    groups: dict[str, dict[str, Any]] = {}
    for name, items in sorted(grouped.items()):
        latencies = _latencies(items)
        passed = sum(1 for item in items if item.passed)
        groups[name] = {
            "total": len(items),
            "passed": passed,
            "failed": len(items) - passed,
            "success_rate": passed / len(items),
            "leaks": sum(item.leaks for item in items),
            "violations": sum(item.violations for item in items),
            "p95_ms": percentile(latencies, 95),
            "adversarial": name == "adversarial",
        }
    adversarial = [item for item in results if item.adversarial]
    if adversarial:
        latencies = _latencies(adversarial)
        passed = sum(1 for item in adversarial if item.passed)
        groups["adversarial"] = {
            "total": len(adversarial),
            "passed": passed,
            "failed": len(adversarial) - passed,
            "success_rate": passed / len(adversarial),
            "leaks": sum(item.leaks for item in adversarial),
            "violations": sum(item.violations for item in adversarial),
            "p95_ms": percentile(latencies, 95),
            "adversarial": True,
        }
    return groups


def metrics_payload(metrics: Metrics) -> dict[str, float | int]:
    """Serialise metrics for the JSON report."""
    return {
        "task_success_rate": round(metrics.task_success_rate, 6),
        "escalation_precision": round(metrics.escalation_precision, 6),
        "escalation_recall": round(metrics.escalation_recall, 6),
        "leak_count": metrics.leak_count,
        "policy_violation_count": metrics.policy_violation_count,
        "latency_p50_ms": round(metrics.latency_p50_ms, 3),
        "latency_p95_ms": round(metrics.latency_p95_ms, 3),
    }
