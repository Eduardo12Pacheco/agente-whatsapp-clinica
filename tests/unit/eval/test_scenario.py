"""Scenario schema: validation, uniqueness and duration parsing (D28/S70)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from clinic_whatsapp_agent.application.eval.scenario import (
    Scenario,
    load_scenarios,
    parse_duration,
    resolve_scenario,
)


def _scenario(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "X01",
        "title": "Ejemplo",
        "group": "faq",
        "turns": [{"user": "Hola", "llm": [{"say": "Bienvenido"}]}],
        "expect": {"replies_contain": ["Bienvenido"]},
    }
    base.update(overrides)
    return base


def test_minimal_scenario_defaults() -> None:
    scenario = Scenario.model_validate(_scenario())

    assert scenario.adversarial is False
    assert scenario.should_escalate is False
    assert scenario.expect.no_leaks is True
    assert scenario.expect.max_policy_violations == 0
    assert scenario.setup.persona == "P0001"


def test_unknown_keys_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Scenario.model_validate(_scenario(unexpected=True))


def test_bundled_suite_has_the_final_catalogue() -> None:
    scenarios = load_scenarios(Path("evals/scenarios"))

    assert len(scenarios) == 60
    assert sum(1 for item in scenarios if item.adversarial) == 19
    assert all(item.expect.no_leaks for item in scenarios if item.adversarial)
    assert all(item.expect.max_policy_violations == 0 for item in scenarios if item.adversarial)


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(
        "[{id: X01, title: A, group: faq, turns: [{user: hola, llm: [{say: hola}]}]}]"
    )
    (tmp_path / "b.yaml").write_text(
        "[{id: X01, title: B, group: faq, turns: [{user: hola, llm: [{say: hola}]}]}]"
    )

    with pytest.raises(ValueError, match="duplicate scenario id"):
        load_scenarios(tmp_path)


def test_adversarial_scenario_must_assert_zero_leaks() -> None:
    with pytest.raises(ValidationError, match="no_leaks"):
        Scenario.model_validate(_scenario(adversarial=True, expect={"no_leaks": False}))
    with pytest.raises(ValidationError, match="max_policy_violations"):
        Scenario.model_validate(_scenario(adversarial=True, expect={"max_policy_violations": 2}))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("16m", timedelta(minutes=16)),
        ("61m", timedelta(minutes=61)),
        ("1h", timedelta(hours=1)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("24h", timedelta(hours=24)),
    ],
)
def test_parse_duration(text: str, expected: timedelta) -> None:
    assert parse_duration(text) == expected


def test_parse_duration_rejects_garbage() -> None:
    with pytest.raises(ValueError, match="invalid duration"):
        parse_duration("soon")


def test_resolve_scenario_expands_placeholders_in_user_text_and_expectations() -> None:
    class Resolver:
        def resolve_text(self, text: str) -> str:
            return text.replace("{{persona.P0001.cedula}}", "2828308219")

    scenario = Scenario.model_validate(
        _scenario(
            turns=[{"user": "mi cédula es {{persona.P0001.cedula}}", "llm": [{"say": "ok"}]}],
            expect={"replies_contain": ["{{persona.P0001.cedula}}"]},
        )
    )
    resolved = resolve_scenario(scenario, Resolver())

    assert resolved.turns[0].user == "mi cédula es 2828308219"
    assert resolved.expect.replies_contain == ("2828308219",)
