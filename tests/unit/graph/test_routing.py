"""Conditional edge routing (Architecture "Nodes, edges")."""

from __future__ import annotations

from langchain_core.messages import AIMessage

from clinic_whatsapp_agent.application.graph.routing import (
    route_after_agent,
    route_after_approval,
    route_after_gate,
    route_after_guard,
)


def test_guard_routes_emergency_and_forced_to_prepare_forced() -> None:
    assert route_after_guard({"guardrail": {"route": "emergency"}}) == "prepare_forced"
    assert route_after_guard({"guardrail": {"route": "forced"}}) == "prepare_forced"
    assert route_after_guard({"guardrail": {"route": "complaint"}}) == "prepare_forced"
    assert route_after_guard({"guardrail": {"route": "canned"}}) == "canned_reply"
    assert route_after_guard({"guardrail": {"route": "agent"}}) == "agent"
    assert route_after_guard({}) == "agent"


def test_agent_routes_tool_calls_through_the_gate() -> None:
    with_tools = {
        "messages": [
            AIMessage(
                content="", tool_calls=[{"name": "x", "args": {}, "id": "1", "type": "tool_call"}]
            )
        ]
    }
    without_tools = {"messages": [AIMessage(content="hola")]}
    assert route_after_agent(with_tools) == "tool_gate"
    assert route_after_agent(without_tools) == "output_guard"
    assert route_after_agent({}) == "output_guard"


def test_gate_routes_approval_and_forced_paths() -> None:
    assert route_after_gate({"approval": {"approval_id": "a"}}) == "approval_gate"
    assert route_after_gate({"forced_tool_calls": [{"name": "x"}]}) == "compose_reply"
    assert route_after_gate({}) == "agent"


def test_approval_routes_forced_or_deterministic_replies() -> None:
    assert route_after_approval({"forced_tool_calls": [{"name": "x"}]}) == "compose_reply"
    assert route_after_approval({"reply": "texto"}) == "compose_reply"
    assert route_after_approval({}) == "agent"
