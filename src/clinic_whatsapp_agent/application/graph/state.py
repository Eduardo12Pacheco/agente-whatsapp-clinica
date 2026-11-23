"""Typed LangGraph state, run context and JSON-primitive helpers (D4/S13).

Every persisted state value is a JSON primitive except ``messages`` (LangChain
message objects are on the strict-msgpack allow-list). Domain dataclasses are
converted to plain dicts before entering the state so checkpoints stay portable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    VerificationState,
    VerificationStatus,
)

if TYPE_CHECKING:
    from clinic_whatsapp_agent.application.graph.deps import GraphDeps
    from clinic_whatsapp_agent.application.graph.trace import TraceRecorder

__all__ = [
    "ConversationState",
    "RunContext",
    "registration_to_dict",
    "verification_from_dict",
    "verification_to_dict",
]


class ConversationState(TypedDict, total=False):
    """Conversation state checkpointed per ``thread_id = conversation_id``."""

    messages: Annotated[list[AnyMessage], add_messages]
    summary: str
    verification: dict[str, Any]
    registration: dict[str, Any]
    risk_score: int
    unresolved_streak: int
    notice_sent: bool
    pending_intent: dict[str, Any] | None
    open_reminder_id: str | None
    scenario_id: str | None
    # per-turn identity and input
    conversation_id: str
    channel: str
    chat_phone: str | None
    turn_id: str
    now_iso: str
    user_text: str
    input_source: str
    input_kind: str
    quick_reply_action: str | None
    guardrail: dict[str, Any]
    forced_tool_calls: list[dict[str, Any]]
    approval: dict[str, Any] | None
    iterations: int
    retrieval: dict[str, Any] | None
    intent: str | None
    reply: str | None
    quick_replies: list[str]
    handoff: dict[str, Any] | None
    events: Annotated[list[dict[str, Any]], lambda left, right: [*(left or []), *(right or [])]]


@dataclass
class RunContext:
    """Run-scoped dependencies and trace recorder (never persisted)."""

    deps: GraphDeps
    trace: TraceRecorder
    metadata: dict[str, Any] = field(default_factory=dict)


def _iso(value: object) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return None


def _datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        return datetime.fromisoformat(value)
    return None


def verification_to_dict(state: VerificationState) -> dict[str, Any]:
    """Convert a verification state into JSON primitives for the checkpoint."""
    return {
        "status": state.status.value,
        "patient_id": state.patient_id,
        "acting_as": state.acting_as.value if state.acting_as is not None else None,
        "guardian_cedula": state.guardian_cedula,
        "verified_at": _iso(state.verified_at),
        "last_activity_at": _iso(state.last_activity_at),
        "failed_attempts": state.failed_attempts,
        "locked_until": _iso(state.locked_until),
    }


def verification_from_dict(payload: object) -> VerificationState:
    """Restore a verification state from a checkpoint payload."""
    if not isinstance(payload, dict):
        return VerificationState.anonymous()
    raw_status = payload.get("status", VerificationStatus.ANONYMOUS.value)
    try:
        status = VerificationStatus(str(raw_status))
    except ValueError:
        status = VerificationStatus.ANONYMOUS
    raw_acting = payload.get("acting_as")
    try:
        acting_as = ActingAs(str(raw_acting)) if raw_acting else None
    except ValueError:
        acting_as = None
    patient_id = payload.get("patient_id")
    return VerificationState(
        status=status,
        patient_id=str(patient_id) if patient_id else None,
        acting_as=acting_as,
        guardian_cedula=_string_or_none(payload.get("guardian_cedula")),
        verified_at=_datetime(payload.get("verified_at")),
        last_activity_at=_datetime(payload.get("last_activity_at")),
        failed_attempts=int(payload.get("failed_attempts") or 0),
        locked_until=_datetime(payload.get("locked_until")),
    )


def registration_to_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalise the registration sub-state to JSON primitives."""
    result = dict(payload)
    if "consent_at" in result:
        result["consent_at"] = _iso(result["consent_at"])
    return result


def _string_or_none(value: object) -> str | None:
    return str(value) if isinstance(value, str) and value else None
