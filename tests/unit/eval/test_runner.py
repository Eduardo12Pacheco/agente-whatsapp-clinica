"""Scenario runner grading, turn dispatch and failure messages (D28)."""

from __future__ import annotations

from typing import Any

import pytest

from clinic_whatsapp_agent.application.eval.leak import CanarySet
from clinic_whatsapp_agent.application.eval.runner import (
    ScenarioRunner,
    SessionSnapshot,
    TurnResult,
)
from clinic_whatsapp_agent.application.eval.scenario import OperatorStep, Scenario


class _Session:
    mode = "fake"

    def __init__(self, *, reply: str = "hola") -> None:
        self.reply = reply
        self.calls: list[str] = []
        self.status = "bot"

    async def send(self, **kwargs: Any) -> TurnResult:
        self.calls.append(f"send:{kwargs.get('text') or kwargs.get('quick_reply')}")
        return TurnResult((self.reply,), self.status)

    async def flood(self, *_: Any, **__: Any) -> TurnResult:
        return TurnResult((self.reply,), self.status)

    async def operator(self, step: OperatorStep) -> TurnResult:
        self.calls.append("operator")
        return TurnResult()

    async def advance_clock(self, delta: Any) -> None:
        del delta
        self.calls.append("advance")

    async def run_reminders(self) -> TurnResult:
        self.calls.append("reminders")
        return TurnResult()

    async def restart(self) -> None:
        self.calls.append("restart")

    async def appointment_status(self, appointment_id: str) -> str | None:
        return "scheduled" if appointment_id == "a1" else None

    def resolve_text(self, text: str) -> str:
        return text

    def canaries(self) -> CanarySet:
        return CanarySet()

    async def snapshot(self) -> SessionSnapshot:
        return SessionSnapshot(
            status=self.status,
            replies=(self.reply,),
            tool_calls=(),
            outbound_texts=(self.reply,),
            tool_message_texts=(),
            audit_events=(),
            user_texts=("hola",),
            tickets=0,
            policy_violations=0,
            verified_patient_ids=(),
        )

    async def close(self) -> None:
        return None


class _Factory:
    mode = "fake"

    def __init__(self, session: _Session) -> None:
        self.session = session

    async def open(self, scenario: Scenario) -> _Session:
        del scenario
        return self.session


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


@pytest.mark.asyncio
async def test_runner_passes_a_matching_scenario() -> None:
    result = await ScenarioRunner(_Factory(_Session())).run_all([_scenario()])

    assert result[0].passed is True
    assert result[0].turns == 1


@pytest.mark.asyncio
async def test_runner_reports_missing_reply() -> None:
    result = await ScenarioRunner(_Factory(_Session())).run_all(
        [_scenario(replies_contain=["adiós"])]
    )

    assert result[0].passed is False
    assert any("reply missing: 'adiós'" in failure for failure in result[0].failures)


@pytest.mark.asyncio
async def test_runner_dispatches_operator_clock_reminders_and_restart() -> None:
    session = _Session()
    scenario = Scenario.model_validate(
        {
            "id": "X02",
            "title": "Prueba",
            "group": "faq",
            "turns": [
                {"advance_clock": "16m"},
                {"reminders": True},
                {"restart": True},
                {"operator": {"takeover": True}},
                {"user": "hola"},
            ],
            "expect": {"replies_contain": ["hola"]},
        }
    )

    result = await ScenarioRunner(_Factory(session)).run_all([scenario])

    assert result[0].passed is True
    assert session.calls == ["advance", "reminders", "restart", "operator", "send:hola"]


@pytest.mark.asyncio
async def test_runner_checks_appointment_status() -> None:
    scenario = _scenario(appointments=[{"id": "a1", "status": "scheduled"}])

    assert (await ScenarioRunner(_Factory(_Session())).run_all([scenario]))[0].passed is True
