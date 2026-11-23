"""Tool registry: the only mapping from tool names to executable handlers (S18)."""

from __future__ import annotations

from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.graph.tools.results import TaggedResult
from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    VerificationState,
)
from clinic_whatsapp_agent.domain.policy.engine import AuthorizedCall

__all__ = [
    "HANDLERS",
    "ToolContext",
    "ToolHandler",
    "ToolOutcome",
    "handler_for",
]

type ToolHandler = Callable[[AuthorizedCall, "ToolContext"], Coroutine[Any, Any, "ToolOutcome"]]


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Per-call facts and services available to a handler."""

    deps: GraphDeps
    conversation_id: str
    now: datetime
    verification: VerificationState
    registration: dict[str, Any] = field(default_factory=dict)
    input_source: str = "text"
    channel_phone: str | None = None
    open_reminder_id: str | None = None
    recent_messages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    """A handler result plus the graph state fields it is allowed to update."""

    result: TaggedResult
    state_updates: Mapping[str, Any] = field(default_factory=dict)


def handler_for(name: str) -> ToolHandler | None:
    """Return the handler registered for ``name`` (never executes it)."""
    return HANDLERS.get(name)


def verification_dict(state: VerificationState) -> dict[str, Any]:
    """Local import-free helper re-exported for handler convenience."""
    from clinic_whatsapp_agent.application.graph.state import verification_to_dict  # noqa: PLC0415

    return verification_to_dict(state)


def acting_from_registration(payload: dict[str, Any]) -> ActingAs:
    """Return the acting role stored in the registration sub-state."""
    return ActingAs(str(payload.get("acting_as") or ActingAs.SELF.value))


# Imported last so handlers can import the types above without a cycle.
from clinic_whatsapp_agent.application.graph.tools.handlers import (  # noqa: E402
    HANDLERS as _HANDLERS,
)

HANDLERS: Mapping[str, ToolHandler] = _HANDLERS
