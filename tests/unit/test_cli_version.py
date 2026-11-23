"""Tests for the Typer command line entry point."""

from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app

runner = CliRunner()


def test_version_command_prints_name_and_version() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert "clinic-wa 0.1.0.dev0" in result.stdout


def test_version_command_json() -> None:
    result = runner.invoke(app, ["version", "--json"])

    assert result.exit_code == 0
    assert '"version": "0.1.0.dev0"' in result.stdout


def test_help_lists_version() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "version" in result.stdout
