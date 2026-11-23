"""Conversation risk score deltas and handoff threshold (D12/D13)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.domain.policy.risk import (
    RiskEvent,
    add_risk,
    risk_delta,
    should_handoff,
)


@pytest.mark.parametrize(
    ("event", "delta"),
    [
        (RiskEvent.INJECTION, 15),
        (RiskEvent.ABUSE, 5),
        (RiskEvent.BLOCKED_OUTPUT, 20),
        (RiskEvent.FLOOD_WINDOW, 10),
    ],
)
def test_risk_events_carry_the_documented_deltas(event: RiskEvent, delta: int) -> None:
    assert risk_delta(event) == delta


def test_add_risk_accumulates_and_clamps_to_one_hundred() -> None:
    assert add_risk(10, RiskEvent.INJECTION) == 25
    assert add_risk(55, RiskEvent.BLOCKED_OUTPUT) == 75
    assert add_risk(95, RiskEvent.BLOCKED_OUTPUT) == 100
    assert add_risk(0, RiskEvent.ABUSE) == 5


def test_handoff_threshold_is_sixty() -> None:
    assert should_handoff(59) is False
    assert should_handoff(60) is True
    assert should_handoff(100) is True
