"""Conversation risk scoring used by guardrails and the output filter (D12/D13)."""

from __future__ import annotations

from enum import StrEnum

_HANDOFF_THRESHOLD = 60
_MAX_SCORE = 100


class RiskEvent(StrEnum):
    """Risk-raising events with their documented score delta."""

    INJECTION = "injection"
    ABUSE = "abuse"
    BLOCKED_OUTPUT = "blocked_output"
    FLOOD_WINDOW = "flood_window"


_DELTAS: dict[RiskEvent, int] = {
    RiskEvent.INJECTION: 15,
    RiskEvent.ABUSE: 5,
    RiskEvent.BLOCKED_OUTPUT: 20,
    RiskEvent.FLOOD_WINDOW: 10,
}


def risk_delta(event: RiskEvent) -> int:
    """Return the score delta for ``event``."""
    return _DELTAS[event]


def add_risk(score: int, event: RiskEvent) -> int:
    """Return the clamped score after applying ``event``."""
    return max(0, min(_MAX_SCORE, score + risk_delta(event)))


def should_handoff(score: int) -> bool:
    """Return whether the conversation risk score requires a human handoff."""
    return score >= _HANDOFF_THRESHOLD


__all__ = ["RiskEvent", "add_risk", "risk_delta", "should_handoff"]
