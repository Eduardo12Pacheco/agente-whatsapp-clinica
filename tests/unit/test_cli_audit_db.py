"""Tests for ``clinic-wa audit verify`` and ``clinic-wa db upgrade`` (T18)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app

runner = CliRunner()


def _seed(home: Path) -> None:
    result = runner.invoke(app, ["seed", "--home", str(home)])
    assert result.exit_code == 0, result.output


def _tamper(home: Path) -> None:
    """Drop the append-only triggers and edit the first audit row."""
    database = home / "clinic.sqlite"
    connection = sqlite3.connect(database)
    try:
        connection.execute("DROP TRIGGER audit_log_no_update")
        connection.execute("DROP TRIGGER audit_log_no_delete")
        connection.execute("UPDATE audit_log SET details = '{}' WHERE seq = 1")
        connection.commit()
    finally:
        connection.close()


def test_db_upgrade_creates_the_schema(tmp_path: Path) -> None:
    home = tmp_path / "home"

    result = runner.invoke(app, ["db", "upgrade", "--home", str(home)])

    assert result.exit_code == 0, result.output
    assert "upgraded" in result.output.lower()
    assert (home / "clinic.sqlite").exists()
    connection = sqlite3.connect(home / "clinic.sqlite")
    try:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        connection.close()
    assert {"patients", "appointments", "audit_log", "alembic_version"} <= tables


def test_audit_verify_reports_the_chain_as_ok(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _seed(home)

    result = runner.invoke(app, ["audit", "verify", "--home", str(home)])

    assert result.exit_code == 0, result.output
    assert "chain ok:" in result.output
    assert "events" in result.output


def test_audit_verify_json_reports_counts(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _seed(home)

    result = runner.invoke(app, ["audit", "verify", "--home", str(home), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["ok"] is True
    assert payload["count"] >= 1
    assert payload["first_broken_seq"] is None


def test_audit_verify_exits_one_on_tamper(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _seed(home)
    _tamper(home)

    result = runner.invoke(app, ["audit", "verify", "--home", str(home)])

    assert result.exit_code == 1
    assert "chain broken at seq 1" in result.output


def test_audit_and_db_help_are_available() -> None:
    audit = runner.invoke(app, ["audit", "verify", "--help"])
    assert audit.exit_code == 0, audit.output
    assert "verify" in audit.stdout.lower() or "chain" in audit.stdout.lower()

    db = runner.invoke(app, ["db", "upgrade", "--help"])
    assert db.exit_code == 0, db.output
    assert "head" in db.stdout.lower() or "migration" in db.stdout.lower()
