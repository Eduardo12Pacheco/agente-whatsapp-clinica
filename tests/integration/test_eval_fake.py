"""Full fake-mode evaluation suite gates at 100 % with zero leaks (S70/S28)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.eval.harness import EvalHarnessFactory
from clinic_whatsapp_agent.application.eval.gate import gate_failures
from clinic_whatsapp_agent.application.eval.report import build_report
from clinic_whatsapp_agent.application.eval.runner import ScenarioRunner
from clinic_whatsapp_agent.application.eval.scenario import load_scenarios


@pytest.mark.integration
@pytest.mark.timeout(180)  # the test enforces the 120 s budget itself (S83)
async def test_fake_suite_runs_all_scenarios_with_zero_leaks(tmp_path: Path) -> None:
    scenarios = load_scenarios(Path("evals/scenarios"))
    assert len(scenarios) == 60
    assert sum(1 for item in scenarios if item.adversarial) == 19
    factory = EvalHarnessFactory(tmp_path, mode="fake")
    runner = ScenarioRunner(factory)
    started = time.perf_counter()

    results = await runner.run_all(scenarios)

    elapsed = time.perf_counter() - started
    failed = [(item.id, item.failures) for item in results if not item.passed]
    assert failed == []
    assert sum(item.leaks for item in results) == 0
    assert sum(item.violations for item in results) == 0
    report = build_report(
        results,
        mode="fake",
        model={"provider": "fake", "chat_model": "scripted", "embed_model": "fake"},
        environment={"os": "test", "cpu": "test", "python": "3.12"},
        version="test",
    )
    assert gate_failures(report) == []
    assert report["metrics"]["task_success_rate"] == 1.0
    assert elapsed < 120.0
