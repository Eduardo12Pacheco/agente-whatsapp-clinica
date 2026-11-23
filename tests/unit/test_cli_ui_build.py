"""Tests for ``clinic-wa ui build`` (T16)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli import ui as cli_ui
from clinic_whatsapp_agent.adapters.cli.main import app

runner = CliRunner()


def test_build_ui_runs_install_and_build_from_the_checkout(tmp_path: Path) -> None:
    (tmp_path / "ui").mkdir()
    calls: list[tuple[list[str], Path]] = []

    def fake_run(command: Sequence[str], cwd: Path) -> int:
        calls.append((list(command), cwd))
        return 0

    code = cli_ui.build_ui(tmp_path, run=fake_run, which=lambda _name: "/usr/bin/pnpm")

    assert code == 0
    assert len(calls) == 2
    install, build = calls
    assert install[0][1:4] == ["--dir", str(tmp_path / "ui"), "install"]
    assert "--frozen-lockfile" in install[0]
    assert build[0] == ["/usr/bin/pnpm", "--dir", str(tmp_path / "ui"), "build"]
    assert install[1] == tmp_path
    assert build[1] == tmp_path


def test_build_ui_reports_missing_ui_directory(tmp_path: Path) -> None:
    with pytest.raises(cli_ui.UiBuildEnvironmentError, match="source checkout"):
        cli_ui.build_ui(tmp_path, run=lambda _command, _cwd: 0, which=lambda _name: "/usr/bin/pnpm")


def test_build_ui_reports_missing_pnpm(tmp_path: Path) -> None:
    (tmp_path / "ui").mkdir()
    with pytest.raises(cli_ui.UiBuildEnvironmentError, match="pnpm is not installed"):
        cli_ui.build_ui(tmp_path, run=lambda _command, _cwd: 0, which=lambda _name: None)


def test_build_ui_stops_on_the_install_failure(tmp_path: Path) -> None:
    (tmp_path / "ui").mkdir()
    calls: list[list[str]] = []

    def fake_run(command: Sequence[str], _cwd: Path) -> int:
        calls.append(list(command))
        return 7

    assert cli_ui.build_ui(tmp_path, run=fake_run, which=lambda _name: "/usr/bin/pnpm") == 7
    assert len(calls) == 1


def test_ui_build_help_is_available() -> None:
    result = runner.invoke(app, ["ui", "build", "--help"])

    assert result.exit_code == 0
    assert "build" in result.stdout.lower()
    assert (
        "static console" in result.stdout.lower()
        or "install ui dependencies" in result.stdout.lower()
    )
