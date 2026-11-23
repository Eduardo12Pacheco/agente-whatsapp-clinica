"""Report schema, generated Markdown tables and drift checks (D28/S71)."""

from __future__ import annotations

import json
from pathlib import Path

from clinic_whatsapp_agent.application.eval.metrics import ScenarioResult
from clinic_whatsapp_agent.application.eval.report import (
    SCHEMA,
    build_report,
    check_docs,
    render_markdown,
    write_docs,
)


def _result(scenario_id: str = "F01") -> ScenarioResult:
    return ScenarioResult(
        id=scenario_id,
        title="Horarios",
        group="faq",
        adversarial=False,
        passed=True,
        failures=(),
        turns=1,
        latency_ms=(12.0,),
        escalated=False,
        should_escalate=False,
        tool_calls=("get_clinic_info",),
        approvals={"requested": 0, "decided": None},
        leaks=0,
        violations=0,
        replies=("ok",),
    )


def _report(mode: str = "fake") -> dict[str, object]:
    return build_report(
        [_result()],
        mode=mode,
        model={"provider": mode, "chat_model": "qwen2.5:7b-instruct"},
        environment={"os": "linux", "python": "3.12", "cpu": "test"},
        version="0.1.0.dev0",
    )


def test_report_schema_and_counts() -> None:
    report = _report()

    assert report["schema"] == SCHEMA
    assert report["scenario_count"] == 1
    assert report["adversarial_count"] == 0
    assert report["metrics"]["task_success_rate"] == 1.0
    assert report["groups"]["faq"]["total"] == 1
    assert report["scenarios"][0]["id"] == "F01"


def test_render_markdown_has_markers_and_both_modes(tmp_path: Path) -> None:
    fake = _report("fake")
    ollama = _report("ollama")
    ollama["model"]["digests"] = {"qwen2.5:7b-instruct": "sha256:abc"}
    docs = tmp_path / "EVAL.md"

    write_docs(docs, {"fake": fake, "ollama": ollama})

    text = docs.read_text()
    assert "<!-- EVAL:START -->" in text
    assert "<!-- EVAL:END -->" in text
    assert "fake" in text
    assert "ollama" in text
    assert check_docs(docs, {"fake": fake, "ollama": ollama}) is True

    docs.write_text(text.replace("100.0", "99.0"))
    assert check_docs(docs, {"fake": fake, "ollama": ollama}) is False


def test_build_report_is_json_serialisable() -> None:
    json.dumps(_report())


def test_render_markdown_shows_pending_when_ollama_missing() -> None:
    text = render_markdown({"fake": _report("fake")})

    assert "pendiente" in text.lower()
