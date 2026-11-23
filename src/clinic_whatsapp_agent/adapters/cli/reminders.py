"""Reminder inspection and one-shot due runs (D23/S51)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.repositories import SqlReminderRepository
from clinic_whatsapp_agent.bootstrap import build_container
from clinic_whatsapp_agent.config import ClockMode, Settings

reminders_app = typer.Typer(
    name="reminders",
    help="Inspect scheduled reminders and run one due scan.",
    no_args_is_help=True,
)


def _settings(home: Path | None, clock: str) -> Settings:
    values: dict[str, object] = {
        "model_provider": "fake",
        "embed_provider": "fake",
        "clock": clock,
    }
    if home is not None:
        values["home"] = home
    return Settings(**values)  # type: ignore[arg-type]


@reminders_app.command("list")
def reminders_list(
    status: str | None = typer.Option(None, "--status", help="Filter by reminder status."),
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
) -> None:
    """List reminder rows ordered by due time."""
    data_dir = Path(home) if home is not None else Settings().home
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "clinic.sqlite"
    upgrade(database)
    engine = make_engine(database)
    try:
        repository = SqlReminderRepository(make_session_factory(engine))
        rows = asyncio.run(repository.list(status=status, limit=500))
        if not rows:
            typer.echo("No reminders found.")
            return
        for row in rows:
            typer.echo(
                f"{row.id} appointment={row.appointment_id} due_at={row.due_at.isoformat()} "
                f"status={row.status}"
            )
    finally:
        engine.dispose()


@reminders_app.command("run-due")
def reminders_run_due(
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
    clock: ClockMode = typer.Option(
        "frozen", "--clock", help="Clock mode: frozen (demo noon), demo or system."
    ),
) -> None:
    """Run exactly one due scan and print how many reminders were sent or skipped."""
    settings = _settings(home, clock)
    asyncio.run(_run_due(settings))


async def _run_due(settings: Settings) -> None:
    container = await build_container(settings)
    try:
        result = await container.reminder_scheduler.run_once()
        typer.echo(f"Reminders: sent={result.sent} skipped={result.skipped}")
        for text in result.texts:
            typer.echo(f"  sent: {text}")
    finally:
        await container.aclose()
