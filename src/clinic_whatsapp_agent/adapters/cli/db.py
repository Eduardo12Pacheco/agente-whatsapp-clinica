"""Database schema commands (D7)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import typer

from clinic_whatsapp_agent.adapters.persistence.db import upgrade
from clinic_whatsapp_agent.config import Settings

db_app = typer.Typer(
    name="db",
    help="Inspect and upgrade the local SQLite schema.",
    no_args_is_help=True,
)


def _database(home: Path | None) -> Path:
    data_dir = Path(home) if home is not None else Settings().home
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "clinic.sqlite"


def _current_revision(database: Path) -> str:
    connection = sqlite3.connect(database)
    try:
        row = connection.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
    finally:
        connection.close()
    return str(row[0]) if row else "unknown"


@db_app.command("upgrade")
def upgrade_command(
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
) -> None:
    """Run Alembic ``upgrade head`` and print the resulting revision."""
    database = _database(home)
    upgrade(database)
    typer.echo(f"Database upgraded to {_current_revision(database)}.")
