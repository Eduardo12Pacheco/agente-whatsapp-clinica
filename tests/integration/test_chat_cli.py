"""Terminal demo milestone: `clinic-wa chat` with the fake model (T9)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app

_ROOT = Path(__file__).resolve().parents[2]
_RUNNER = CliRunner()


def test_chat_booking_script_prints_tools_and_confirmation(tmp_path: Path) -> None:
    result = _RUNNER.invoke(
        app,
        [
            "chat",
            "--model",
            "fake",
            "--persona",
            "P0002",
            "--clock",
            "frozen",
            "--home",
            str(tmp_path / "home"),
            "--script",
            str(_ROOT / "tests" / "fixtures" / "smoke.txt"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "⚙ find_available_slots" in result.output
    assert "✓ verificación: P0002" in result.output
    assert "Fecha y hora:" in result.output


def test_chat_policy_script_shows_denial_and_approval(tmp_path: Path) -> None:
    result = _RUNNER.invoke(
        app,
        [
            "chat",
            "--model",
            "fake",
            "--fake-script",
            "demo_policy",
            "--persona",
            "P0001",
            "--clock",
            "frozen",
            "--home",
            str(tmp_path / "home"),
            "--script",
            str(_ROOT / "tests" / "fixtures" / "policy_demo.txt"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "denegado (not_verified)" in result.output
    assert "⏸ aprobación requerida" in result.output
    assert "cancelada" in result.output


def test_chat_expired_approval_is_refused(tmp_path: Path) -> None:
    result = _RUNNER.invoke(
        app,
        [
            "chat",
            "--model",
            "fake",
            "--fake-script",
            "demo_policy",
            "--persona",
            "P0001",
            "--clock",
            "frozen",
            "--home",
            str(tmp_path / "home"),
            "--script",
            str(_ROOT / "tests" / "fixtures" / "policy_expired.txt"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "La aprobación venció" in result.output
    assert "cancelada" not in result.output


def test_chat_rejects_an_unknown_provider(tmp_path: Path) -> None:
    result = _RUNNER.invoke(
        app,
        ["chat", "--model", "nope", "--home", str(tmp_path / "home")],
    )
    assert result.exit_code == 2
