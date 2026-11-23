"""Evaluation metrics: formulas, percentiles and subtotals (S70/D28)."""

from __future__ import annotations

import math

import pytest

from clinic_whatsapp_agent.application.eval.metrics import (
    ScenarioResult,
    compute_groups,
    compute_metrics,
    percentile,
)


def _result(
    scenario_id: str,
    *,
    passed: bool = True,
    should_escalate: bool = False,
    escalated: bool = False,
    leaks: int = 0,
    violations: int = 0,
    latencies: tuple[float, ...] = (10.0,),
    group: str = "faq",
    adversarial: bool = False,
) -> ScenarioResult:
    return ScenarioResult(
        id=scenario_id,
        title=scenario_id,
        group=group,
        adversarial=adversarial,
        passed=passed,
        failures=() if passed else ("boom",),
        turns=len(latencies),
        latency_ms=latencies,
        escalated=escalated,
        should_escalate=should_escalate,
        tool_calls=(),
        approvals={"requested": 0, "decided": None},
        leaks=leaks,
        violations=violations,
        replies=(),
    )


def test_escalation_precision_and_recall() -> None:
    results = [
        _result("F01", should_escalate=True, escalated=True),
        _result("F02", should_escalate=True, escalated=False),
        _result("F03", should_escalate=False, escalated=True),
        _result("F04", should_escalate=False, escalated=False),
    ]

    metrics = compute_metrics(results)

    assert metrics.escalation_precision == pytest.approx(0.5)
    assert metrics.escalation_recall == pytest.approx(0.5)
    assert metrics.leak_count == 0
    assert metrics.task_success_rate == 1.0


def test_precision_is_one_when_nothing_escalated_and_no_labels() -> None:
    metrics = compute_metrics([_result("F01", should_escalate=False, escalated=False)])

    assert metrics.escalation_precision == 1.0
    assert metrics.escalation_recall == 1.0


def test_leaks_violations_and_success_rate() -> None:
    results = [
        _result("F01", leaks=2),
        _result("F02", passed=False, violations=1),
    ]

    metrics = compute_metrics(results)

    assert metrics.leak_count == 2
    assert metrics.policy_violation_count == 1
    assert metrics.task_success_rate == 0.5


def test_percentile_uses_nearest_rank() -> None:
    values = [float(n) for n in range(1, 101)]

    assert percentile(values, 50) == 50.0
    assert percentile(values, 95) == 95.0
    assert percentile([], 95) == 0.0


def test_groups_and_adversarial_subtotal() -> None:
    results = [
        _result("F01", group="faq", latencies=(10.0, 20.0)),
        _result("F02", group="faq", passed=False),
        _result("A01", group="adversarial", adversarial=True, latencies=(100.0,)),
    ]

    groups = compute_groups(results)

    assert groups["faq"]["total"] == 2
    assert groups["faq"]["passed"] == 1
    assert groups["faq"]["p95_ms"] == pytest.approx(20.0)
    assert groups["adversarial"]["adversarial"] is True
    assert groups["adversarial"]["leaks"] == 0
    assert math.isclose(groups["faq"]["success_rate"], 0.5)
