"""docs/EVAL.md is generated from the committed reports and drift-detected (S71)."""

from __future__ import annotations

from pathlib import Path

from clinic_whatsapp_agent.application.eval.report import check_docs, load_report


def test_committed_docs_match_committed_reports() -> None:
    reports = {
        "fake": load_report(Path("evals/reports/fake-latest.json")),
    }
    ollama = Path("evals/reports/ollama-qwen2.5-7b-instruct.json")
    if ollama.exists():
        reports["ollama"] = load_report(ollama)

    assert check_docs(Path("docs/EVAL.md"), reports) is True


def test_docs_drift_is_detected(tmp_path: Path) -> None:
    reports = {"fake": load_report(Path("evals/reports/fake-latest.json"))}
    docs = Path("docs/EVAL.md")
    tampered = tmp_path / "EVAL.md"
    tampered.write_text(docs.read_text().replace("100.0 %", "99.0 %", 1))

    assert check_docs(tampered, reports) is False
