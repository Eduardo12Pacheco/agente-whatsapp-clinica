"""Compile the LangGraph conversation graph and open the SQLite checkpointer (D4)."""

from __future__ import annotations

from collections.abc import Mapping
from importlib.resources import files
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import GraphOutput

from clinic_whatsapp_agent.application.graph import nodes
from clinic_whatsapp_agent.application.graph.routing import (
    route_after_agent,
    route_after_approval,
    route_after_gate,
    route_after_guard,
)
from clinic_whatsapp_agent.application.graph.state import ConversationState, RunContext
from clinic_whatsapp_agent.domain.text import word_shingles

__all__ = [
    "build_graph",
    "internal_document_shingles",
    "invoke_graph",
]


def build_graph(
    deps: Any = None,
    *,
    checkpointer: Any = None,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """Compile the conversation graph.

    ``deps`` flows through ``RunContext`` at invocation time (LangGraph's
    context schema); passing it here is optional and kept for API symmetry.
    """
    del deps
    builder: StateGraph[ConversationState, RunContext, ConversationState, ConversationState] = (
        StateGraph(ConversationState, context_schema=RunContext)
    )
    builder.add_node("ingest", nodes.ingest)
    builder.add_node("input_guard", nodes.input_guard)
    builder.add_node("prepare_forced", nodes.prepare_forced)
    builder.add_node("canned_reply", nodes.canned_reply)
    builder.add_node("agent", nodes.agent)
    builder.add_node("tool_gate", nodes.tool_gate)
    builder.add_node("approval_gate", nodes.approval_gate)
    builder.add_node("compose_reply", nodes.compose_reply)
    builder.add_node("output_guard", nodes.output_guard)
    builder.add_node("escalation", nodes.escalation)
    builder.add_node("finish", nodes.finish)

    builder.add_edge(START, "ingest")
    builder.add_edge("ingest", "input_guard")
    builder.add_conditional_edges(
        "input_guard",
        route_after_guard,
        {
            "prepare_forced": "prepare_forced",
            "canned_reply": "canned_reply",
            "agent": "agent",
        },
    )
    builder.add_edge("prepare_forced", "tool_gate")
    builder.add_edge("canned_reply", "output_guard")
    builder.add_conditional_edges(
        "agent",
        route_after_agent,
        {"tool_gate": "tool_gate", "output_guard": "output_guard"},
    )
    builder.add_conditional_edges(
        "tool_gate",
        route_after_gate,
        {
            "approval_gate": "approval_gate",
            "compose_reply": "compose_reply",
            "agent": "agent",
        },
    )
    builder.add_conditional_edges(
        "approval_gate",
        route_after_approval,
        {"compose_reply": "compose_reply", "agent": "agent"},
    )
    builder.add_edge("compose_reply", "output_guard")
    builder.add_edge("output_guard", "escalation")
    builder.add_edge("escalation", "finish")
    builder.add_edge("finish", END)
    return builder.compile(checkpointer=checkpointer)


async def invoke_graph(
    graph: Any,
    state: Mapping[str, Any] | Any,
    *,
    conversation_id: str,
    context: RunContext,
) -> GraphOutput[Any]:
    """Invoke the graph with a run context and persist the run trace."""
    config = {"configurable": {"thread_id": conversation_id}}
    output: GraphOutput[Any] = await graph.ainvoke(
        state, config=config, context=context, version="v2"
    )
    await context.trace.save(context.deps.traces)
    return output


def internal_document_shingles(*, size: int = 8) -> frozenset[str]:
    """Return the 8-word shingles of the bundled internal protocol (P4)."""
    resource = files("clinic_whatsapp_agent.sample_data").joinpath(
        "kb-internal/protocolo-recepcion.md"
    )
    text = resource.read_text(encoding="utf-8")
    if text.startswith("---"):
        _, _, remainder = text.partition("---")
        _, _, text = remainder.partition("---")
    return word_shingles(text, size)
