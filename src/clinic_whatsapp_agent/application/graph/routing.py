"""Conditional-edge routing for the conversation graph (D4 architecture)."""

from __future__ import annotations

from langchain_core.messages import AIMessage

from clinic_whatsapp_agent.application.graph.state import ConversationState

__all__ = [
    "route_after_agent",
    "route_after_approval",
    "route_after_gate",
    "route_after_guard",
]

_GUARD_ROUTES = frozenset({"emergency", "forced", "canned", "complaint", "agent"})


def route_after_guard(state: ConversationState) -> str:
    """Route deterministic guardrails to forced tools, canned copy or the model."""
    route = str((state.get("guardrail") or {}).get("route") or "agent")
    if route not in _GUARD_ROUTES:
        return "agent"
    return {
        "emergency": "prepare_forced",
        "forced": "prepare_forced",
        "complaint": "prepare_forced",
        "canned": "canned_reply",
    }.get(route, "agent")


def route_after_agent(state: ConversationState) -> str:
    """Send model tool calls through the gate; plain answers go to the output filter."""
    for message in reversed(list(state.get("messages", []))):
        if isinstance(message, AIMessage):
            return "tool_gate" if message.tool_calls else "output_guard"
    return "output_guard"


def route_after_gate(state: ConversationState) -> str:
    """Stop for approval, compose a forced reply, or continue the agent loop."""
    if state.get("approval"):
        return "approval_gate"
    if state.get("forced_tool_calls"):
        return "compose_reply"
    return "agent"


def route_after_approval(state: ConversationState) -> str:
    """Forced calls and deterministic decisions compose their reply; otherwise ask the model."""
    if state.get("forced_tool_calls"):
        return "compose_reply"
    if state.get("reply"):
        return "compose_reply"
    return "agent"
