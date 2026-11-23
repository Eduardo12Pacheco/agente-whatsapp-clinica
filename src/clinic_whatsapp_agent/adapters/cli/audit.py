"""Audit-log inspection commands (S56/D25)."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import make_engine, upgrade
from clinic_whatsapp_agent.config import Settings

audit_app = typer.Typer(
    name="audit",
    help="Inspect and verify the append-only audit log.",
    no_args_is_help=True,
)


def _database(home: Path | None) -> Path:
    """Resolve the business database path and make sure migrations ran."""
    data_dir = Path(home) if home is not None else Settings().home
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "clinic.sqlite"
    upgrade(database)
    return database


@audit_app.command("verify")
def verify(
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the result as JSON."),
) -> None:
    """Recompute the hash chain and report the first broken sequence.

    Exit code 0 means the chain is intact; 1 means it was tampered with.
    """
    database = _database(home)
    engine = make_engine(database)
    try:
        status = HashChainedAuditLog(engine).verify_sync()
    finally:
        engine.dispose()

    if as_json:
        typer.echo(
            json.dumps(
                {
                    "ok": status.ok,
                    "count": status.count,
                    "first_broken_seq": status.first_broken_seq,
                    "reason": status.reason,
                }
            )
        )
    elif status.ok:
        typer.echo(f"chain ok: {status.count} events")
    else:
        typer.echo(f"chain broken at seq {status.first_broken_seq}: {status.reason}", err=True)

    if not status.ok:
        raise typer.Exit(code=1)
