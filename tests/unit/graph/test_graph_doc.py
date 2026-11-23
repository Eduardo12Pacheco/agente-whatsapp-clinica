"""The committed Mermaid document matches the compiled graph (S75)."""

from __future__ import annotations

from pathlib import Path

from clinic_whatsapp_agent.adapters.cli.graph import render_mermaid

_DOC = Path("docs/graph.md")
_REQUIRED_NODES = {
    "ingest",
    "input_guard",
    "prepare_forced",
    "canned_reply",
    "agent",
    "tool_gate",
    "approval_gate",
    "compose_reply",
    "output_guard",
    "escalation",
    "finish",
}


def test_committed_graph_document_matches_the_compiled_graph() -> None:
    text = _DOC.read_text(encoding="utf-8")
    start = text.index("```mermaid\n") + len("```mermaid\n")
    end = text.index("```", start)
    assert text[start:end].strip() == render_mermaid().strip()


def test_mermaid_contains_every_planned_node() -> None:
    mermaid = render_mermaid()
    for node in _REQUIRED_NODES:
        assert f"{node}(" in mermaid
