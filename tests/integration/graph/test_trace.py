"""Trace persistence and redaction (S57/D26)."""

from __future__ import annotations

import json
from pathlib import Path

from tests.support.graph_harness import GraphHarness

_SCRIPT = """
script_id: default
entries:
  - call: {tool: verify_identity, args: {cedula: "{{persona.P0002.cedula}}", birth_date: "{{persona.P0002.birth_date}}"}}
  - say: "Su identidad quedó verificada."
"""


async def test_booking_run_persists_a_redacted_trace_with_tokens(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _SCRIPT})
    try:
        await harness.send("Verifique mi identidad")
        traces = await harness.deps.traces.list(conversation_id="conv_test")
        assert len(traces) == 1
        trace = traces[0]
        nodes = [step["node"] for step in trace.steps]
        assert len(nodes) >= 6
        assert {"ingest", "input_guard", "agent", "tool_gate", "output_guard", "finish"} <= set(
            nodes
        )
        assert trace.input_tokens > 0
        assert trace.output_tokens > 0
        assert trace.duration_ms >= 0
        assert all(step["duration_ms"] >= 0 for step in trace.steps)
        by_node = {step["node"]: step for step in trace.steps}
        assert by_node["input_guard"]["data"]["route"] in {"agent", "forced", "canned", "emergency"}
        assert by_node["agent"]["data"]["intent"] == "identity"
        tool_steps = [
            step for step in trace.steps if step.get("data", {}).get("tool") == "verify_identity"
        ]
        assert tool_steps
        assert tool_steps[0]["data"]["decision"] == "allow"
        assert all("state fields updated" not in step["summary"] for step in trace.steps)
        cedula = harness.patient("P0002").cedula
        payload = json.dumps({"steps": trace.steps, "policy": trace.policy}, ensure_ascii=False)
        assert cedula not in payload
        assert "+593 99 000" not in payload
    finally:
        await harness.close()
