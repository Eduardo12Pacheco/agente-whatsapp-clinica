"""``clinic-wa doctor`` checks and exit codes (D33/T6 acceptance)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app

runner = CliRunner()


@pytest.fixture(autouse=True)
def _home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path / "home"))


def test_doctor_offline_exits_zero_and_reports_sqlite_vec() -> None:
    result = runner.invoke(app, ["doctor", "--offline"])
    assert result.exit_code == 0, result.output
    assert "sqlite-vec: loaded" in result.output
    assert "python:" in result.output
    assert "sqlite: " in result.output
    assert "ollama: skipped (offline)" in result.output


def test_doctor_json_contains_every_check() -> None:
    result = runner.invoke(app, ["doctor", "--offline", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    names = {check["name"] for check in payload["checks"]}
    assert {"python", "sqlite", "sqlite-vec", "ports", "data-dir"} <= names
    assert payload["exit_code"] == 0


def test_doctor_reports_unreachable_ollama_with_commands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLINIC_OLLAMA_URL", "http://127.0.0.1:9")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 3, result.output
    assert "docker start ollama-agentes" in result.output
    assert "ollama pull qwen2.5:7b-instruct" in result.output


def test_doctor_skips_ollama_when_provider_is_fake(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLINIC_MODEL_PROVIDER", "fake")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "ollama: skipped (provider fake)" in result.output


def test_docs_settings_write_then_check(tmp_path: Path) -> None:
    target = tmp_path / "CONFIGURATION.md"
    result = runner.invoke(app, ["docs", "settings", "--write", "--path", str(target)])
    assert result.exit_code == 0, result.output
    assert target.exists()
    result = runner.invoke(app, ["docs", "settings", "--check", "--path", str(target)])
    assert result.exit_code == 0, result.output
    target.write_text(target.read_text(encoding="utf-8") + "\nrogue\n", encoding="utf-8")
    result = runner.invoke(app, ["docs", "settings", "--check", "--path", str(target)])
    assert result.exit_code == 1
    assert "drift" in result.output.lower()


def test_docs_settings_check_missing_file(tmp_path: Path) -> None:
    result = runner.invoke(
        app, ["docs", "settings", "--check", "--path", str(tmp_path / "missing.md")]
    )
    assert result.exit_code == 1


def test_help_lists_new_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "doctor" in result.output
    assert "docs" in result.output
