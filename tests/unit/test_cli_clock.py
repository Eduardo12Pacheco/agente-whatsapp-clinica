"""CLI clock and reminder inspection commands."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app

runner = CliRunner()


def test_clock_show_json() -> None:
    result = runner.invoke(app, ["clock", "show", "--mode", "frozen", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["local_now"].startswith("2026-12-01T12:00:00")


def test_clock_advance_and_reset_demo() -> None:
    advance = runner.invoke(app, ["clock", "advance", "+1h", "--mode", "demo"])
    assert advance.exit_code == 0, advance.output
    reset = runner.invoke(app, ["clock", "reset", "--mode", "demo"])
    assert reset.exit_code == 0, reset.output


def test_clock_rejects_bad_duration_and_system_advance() -> None:
    bad = runner.invoke(app, ["clock", "advance", "tomorrow", "--mode", "demo"])
    assert bad.exit_code != 0
    system = runner.invoke(app, ["clock", "advance", "+1h", "--mode", "system"])
    assert system.exit_code == 2


def test_reminders_list_empty_database(tmp_path: Path) -> None:
    result = runner.invoke(app, ["reminders", "list", "--home", str(tmp_path / "home")])
    assert result.exit_code == 0, result.output
    assert "No reminders found." in result.output


def test_reminders_help_lists_commands() -> None:
    result = runner.invoke(app, ["reminders", "--help"])
    assert result.exit_code == 0
    assert "list" in result.output
    assert "run-due" in result.output
