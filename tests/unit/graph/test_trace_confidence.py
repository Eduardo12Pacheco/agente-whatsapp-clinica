"""Intent confidence is only shown when it is measured (T31/WP-5)."""

from __future__ import annotations

from datetime import UTC, datetime

from clinic_whatsapp_agent.application.graph.trace import TraceRecorder, turn_decision


def _recorder(*, route: str, tool: str | None) -> TraceRecorder:
    recorder = TraceRecorder(
        conversation_id="conv_test",
        run_id="run_test",
        model="scripted",
        started_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
    )
    recorder.add_step("input_guard", duration_ms=1.0, data={"route": route, "guardrails": []})
    recorder.add_step("agent", duration_ms=1.0, data={"intent": "booking"})
    if tool is not None:
        recorder.add_policy(tool=tool, decision="allow")
        recorder.add_step(
            "tool_gate",
            duration_ms=1.0,
            data={"tool": tool, "decision": "allow", "rule": None, "code": None},
        )
    recorder.add_step("output_guard", duration_ms=1.0, data={"blocked": False})
    return recorder


def _decision(recorder: TraceRecorder, *, retrieval: dict[str, object] | None) -> dict[str, object]:
    return turn_decision(
        {
            "intent": "booking",
            "verification": {"status": "anonymous"},
            "retrieval": retrieval,
            "risk_score": 0,
        },
        recorder,
    )


def test_tool_backed_turn_without_retrieval_has_no_fabricated_confidence() -> None:
    recorder = _recorder(route="agent", tool="find_available_slots")

    decision = _decision(recorder, retrieval=None)

    assert decision["intent_confidence"] is None


def test_forced_route_without_retrieval_has_no_fabricated_confidence() -> None:
    recorder = _recorder(route="forced", tool="confirm_appointment")

    decision = _decision(recorder, retrieval=None)

    assert decision["intent_confidence"] is None


def test_retrieval_confidence_is_preserved_when_measured() -> None:
    recorder = _recorder(route="agent", tool="search_knowledge")

    decision = _decision(recorder, retrieval={"confidence": 0.4267})

    assert decision["intent_confidence"] == 0.43
