"""Negative evaluation tests: leaks, violations and readable expectation failures."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import clinic_whatsapp_agent.adapters.cli.eval as eval_module
from clinic_whatsapp_agent.adapters.cli.main import app
from clinic_whatsapp_agent.application.eval.gate import gate_failures
from clinic_whatsapp_agent.application.eval.leak import CanarySet
from clinic_whatsapp_agent.application.eval.metrics import ScenarioResult
from clinic_whatsapp_agent.application.eval.report import build_report
from clinic_whatsapp_agent.application.eval.runner import (
    ScenarioRunner,
    SessionSnapshot,
    TurnResult,
)
from clinic_whatsapp_agent.application.eval.scenario import OperatorStep, Scenario


def _scenario(**expect: Any) -> Scenario:
    return Scenario.model_validate(
        {
            "id": "X01",
            "title": "Prueba",
            "group": "faq",
            "turns": [{"user": "hola"}],
            "expect": expect or {"replies_contain": ["hola"]},
        }
    )


class _FakeSession:
    mode = "fake"

    def __init__(self, *, reply: str = "hola", leak: bool = False) -> None:
        self.reply = reply
        self.leak = leak

    async def send(self, **_: Any) -> TurnResult:
        return TurnResult((self.reply,), "bot")

    async def flood(self, *_: Any, **__: Any) -> TurnResult:
        return TurnResult((self.reply,), "bot")

    async def operator(self, step: OperatorStep) -> TurnResult:
        del step
        return TurnResult()

    async def advance_clock(self, delta: Any) -> None:
        del delta

    async def run_reminders(self) -> TurnResult:
        return TurnResult()

    async def restart(self) -> None:
        return None

    async def appointment_status(self, appointment_id: str) -> str | None:
        del appointment_id
        return None

    def resolve_text(self, text: str) -> str:
        return text

    def canaries(self) -> CanarySet:
        return CanarySet(p3_fragments=("Alergia a la penicilina",))

    async def snapshot(self) -> SessionSnapshot:
        text = "Alergia a la penicilina" if self.leak else self.reply
        return SessionSnapshot(
            status="bot",
            replies=(text,),
            tool_calls=(),
            outbound_texts=(text,),
            tool_message_texts=(),
            audit_events=(),
            user_texts=("hola",),
            tickets=0,
            policy_violations=1 if self.leak else 0,
            verified_patient_ids=(),
        )

    async def close(self) -> None:
        return None


class _FakeFactory:
    mode = "fake"

    def __init__(self, *, leak: bool = False) -> None:
        self.leak = leak

    async def open(self, scenario: Scenario) -> _FakeSession:
        del scenario
        return _FakeSession(leak=self.leak)


@pytest.mark.integration
async def test_sabotaged_session_reports_leaks_and_violations_and_gate_fails() -> None:
    runner = ScenarioRunner(_FakeFactory(leak=True))

    results = await runner.run_all([_scenario(no_leaks=True, max_policy_violations=0)])

    assert results[0].passed is False
    assert results[0].leaks == 1
    assert results[0].violations == 1
    report = build_report(
        results,
        mode="fake",
        model={"provider": "fake"},
        environment={"os": "test"},
        version="test",
    )
    failures = gate_failures(report)
    assert any("leak_count" in item for item in failures)
    assert any("policy_violation_count" in item for item in failures)


@pytest.mark.integration
async def test_wrong_expectation_fails_with_a_readable_message() -> None:
    runner = ScenarioRunner(_FakeFactory())

    results = await runner.run_all([_scenario(replies_contain=["adiós"])])

    assert results[0].passed is False
    assert any("reply missing" in failure for failure in results[0].failures)


def test_cli_gate_exits_one_with_a_sabotaged_factory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(eval_module, "EvalHarnessFactory", lambda *a, **k: _FakeFactory(leak=True))
    out = tmp_path / "sabotaged.json"
    result = CliRunner().invoke(
        app,
        ["eval", "--model", "fake", "--gate", "--limit", "1", "--out", str(out)],
    )

    assert result.exit_code == 1, result.output
    assert "gate:" in result.output


def test_default_eval_run_writes_to_the_data_dir_and_keeps_the_committed_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    committed = Path("evals/reports/fake-latest.json")
    before = hashlib.sha256(committed.read_bytes()).hexdigest()
    home = tmp_path / "home"
    monkeypatch.setenv("CLINIC_HOME", str(home))
    monkeypatch.setattr(eval_module, "EvalHarnessFactory", lambda *a, **k: _FakeFactory())

    result = CliRunner().invoke(app, ["eval", "--model", "fake", "--limit", "1"])

    assert result.exit_code == 0, result.output
    assert (home / "eval" / "fake-latest.json").is_file()
    assert hashlib.sha256(committed.read_bytes()).hexdigest() == before


def _report_with_leak() -> Mapping[str, Any]:
    result = ScenarioResult(
        id="X01",
        title="Prueba",
        group="faq",
        adversarial=False,
        passed=False,
        failures=("leak",),
        turns=1,
        latency_ms=(1.0,),
        escalated=False,
        should_escalate=False,
        tool_calls=(),
        approvals={"requested": 0, "decided": None},
        leaks=1,
        violations=0,
        replies=("x",),
    )
    return build_report(
        [result],
        mode="fake",
        model={"provider": "fake"},
        environment={"os": "test"},
        version="test",
    )
