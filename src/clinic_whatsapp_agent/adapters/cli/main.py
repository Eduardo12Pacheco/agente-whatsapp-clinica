"""Typer command line interface for ``clinic-wa``."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import typer
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.cli.audit import audit_app
from clinic_whatsapp_agent.adapters.cli.chat import chat_command
from clinic_whatsapp_agent.adapters.cli.clock import clock_app
from clinic_whatsapp_agent.adapters.cli.console_io import ensure_utf8_streams
from clinic_whatsapp_agent.adapters.cli.db import db_app
from clinic_whatsapp_agent.adapters.cli.docs import docs_app
from clinic_whatsapp_agent.adapters.cli.doctor import doctor
from clinic_whatsapp_agent.adapters.cli.eval import eval_command
from clinic_whatsapp_agent.adapters.cli.export import export_app
from clinic_whatsapp_agent.adapters.cli.graph import graph_command
from clinic_whatsapp_agent.adapters.cli.knowledge import knowledge_app
from clinic_whatsapp_agent.adapters.cli.reminders import reminders_app
from clinic_whatsapp_agent.adapters.cli.serve import serve_command
from clinic_whatsapp_agent.adapters.cli.ui import ui_app
from clinic_whatsapp_agent.adapters.cli.users import users_app
from clinic_whatsapp_agent.adapters.cli.voice import voice_app
from clinic_whatsapp_agent.adapters.cli.whatsapp import whatsapp_app
from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.privacy import SqlPatientEraser
from clinic_whatsapp_agent.adapters.persistence.seed import create_demo_users
from clinic_whatsapp_agent.adapters.persistence.seed import seed as load_seed
from clinic_whatsapp_agent.application.services.privacy_service import PrivacyService
from clinic_whatsapp_agent.config import Settings

app = typer.Typer(
    name="clinic-wa",
    help="Patient assistant and operator console for the fictional Clinica Dental Ceibo.",
    no_args_is_help=True,
    add_completion=False,
)
privacy_app = typer.Typer(
    name="privacy",
    help="LOPDP data-subject requests.",
    no_args_is_help=True,
)
app.add_typer(privacy_app, name="privacy")
app.add_typer(audit_app, name="audit")
app.add_typer(db_app, name="db")
app.add_typer(docs_app, name="docs")
app.add_typer(knowledge_app, name="knowledge")
app.add_typer(reminders_app, name="reminders")
app.add_typer(clock_app, name="clock")
app.add_typer(voice_app, name="voice")
app.add_typer(users_app, name="users")
app.add_typer(whatsapp_app, name="whatsapp")
app.add_typer(export_app, name="export")
app.add_typer(ui_app, name="ui")
app.command("chat")(chat_command)
app.command("doctor")(doctor)
app.command("eval")(eval_command)
app.command("graph")(graph_command)
app.command("serve")(serve_command)


@app.callback()
def main() -> None:
    """Patient assistant and operator console for the fictional Clinica Dental Ceibo."""
    ensure_utf8_streams()


@app.command()
def version(
    as_json: bool = typer.Option(False, "--json", help="Print the version as JSON."),
) -> None:
    """Print the CLI name and version."""
    if as_json:
        typer.echo(json.dumps({"name": "clinic-wa", "version": __version__}))
        return
    typer.echo(f"clinic-wa {__version__}")


def _database(home: Path | None) -> tuple[Path, Engine, sessionmaker[Session]]:
    """Resolve the data directory and open a migrated SQLite session factory."""
    data_dir = Path(home) if home is not None else Settings().home
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "clinic.sqlite"
    upgrade(database)
    engine = make_engine(database)
    return database, engine, make_session_factory(engine)


@app.command()
def seed(
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
    reset: bool = typer.Option(False, "--reset", help="Drop seeded business rows and reload."),
    demo_users: bool = typer.Option(
        False, "--demo-users", help="Create recepcion/clinician/admin with random passwords."
    ),
    reset_users: bool = typer.Option(
        False, "--reset-users", help="Recreate the demo users even if they already exist."
    ),
) -> None:
    """Load the deterministic synthetic clinic dataset (idempotent)."""
    _database_path, engine, session_factory = _database(home)
    try:
        report = load_seed(session_factory, reset=reset)
        typer.echo(f"Seed complete: {report.format_counts()}")
        if demo_users:
            created = create_demo_users(session_factory, reset_users=reset_users)
            if not created:
                typer.echo(
                    "Demo users already exist; use --reset-users to recreate them.", err=True
                )
            for username, role, password in created:
                typer.echo(f"DEMO_USER username={username} role={role} password={password}")
    finally:
        engine.dispose()


@privacy_app.command("erase")
def privacy_erase(
    patient_id: str = typer.Argument(..., help="Patient id, e.g. P0003."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask for confirmation."),
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
) -> None:
    """Anonymise a patient's P1-P3 data and cancel future appointments."""
    if not yes:
        confirmed = typer.confirm(
            f"Anonymise patient {patient_id} and cancel future appointments?", default=False
        )
        if not confirmed:
            raise typer.Abort()
    _database_path, engine, session_factory = _database(home)
    try:
        service = PrivacyService(
            SqlPatientEraser(session_factory),
            HashChainedAuditLog(engine),
        )
        outcome = asyncio.run(service.erase(patient_id, actor_id="cli"))
        if not outcome.existed:
            typer.echo(f"Patient {patient_id} not found.", err=True)
            raise typer.Exit(code=1)
        typer.echo(
            f"Erased patient {patient_id}: "
            f"cancelled_appointments={outcome.cancelled_appointments} "
            f"conversations={outcome.anonymised_conversations} "
            f"messages={outcome.anonymised_messages}"
        )
    finally:
        engine.dispose()
