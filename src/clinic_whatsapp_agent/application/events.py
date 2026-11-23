"""Typed agent events emitted by the graph and consumed by the SDK/CLI/SSE (S72)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

__all__ = [
    "AgentEvent",
    "ApprovalRequestedEvent",
    "ErrorEvent",
    "HandoffEvent",
    "MessageEvent",
    "PolicyDecisionEvent",
    "ToolCallEvent",
    "VerificationEvent",
]


@dataclass(frozen=True, slots=True)
class MessageEvent:
    """An outgoing agent message."""

    conversation_id: str
    text: str
    created_at: datetime | None = None
    quick_replies: tuple[str, ...] = ()
    kind: str = "message"


@dataclass(frozen=True, slots=True)
class ToolCallEvent:
    """A tool call with its stable policy decision."""

    conversation_id: str
    tool: str
    decision: str
    duration_ms: float = 0.0
    rule: str | None = None
    detail: str | None = None
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PolicyDecisionEvent:
    """A policy decision recorded for the operator timeline."""

    conversation_id: str
    decision: str
    tool: str
    code: str | None = None
    rule: str | None = None


@dataclass(frozen=True, slots=True)
class VerificationEvent:
    """Identity verification outcome (never the raw credentials)."""

    conversation_id: str
    verified: bool
    patient_id: str | None = None
    locked: bool = False


@dataclass(frozen=True, slots=True)
class ApprovalRequestedEvent:
    """A high-risk call stopped for human approval."""

    conversation_id: str
    approval_id: str
    tool: str
    rule: str
    risk: str
    description: str
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class HandoffEvent:
    """A ticket was created and the conversation handed to a human."""

    conversation_id: str
    ticket_id: str
    reason: str
    priority: str = "normal"


@dataclass(frozen=True, slots=True)
class ErrorEvent:
    """A recoverable run error surfaced to the caller."""

    conversation_id: str
    code: str
    detail: str = ""


type AgentEvent = (
    MessageEvent
    | ToolCallEvent
    | PolicyDecisionEvent
    | VerificationEvent
    | ApprovalRequestedEvent
    | HandoffEvent
    | ErrorEvent
)
