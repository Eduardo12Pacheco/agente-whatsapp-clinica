"""Typer command line interface for ``clinic-wa``."""

from __future__ import annotations

import json

import typer

from clinic_whatsapp_agent import __version__

app = typer.Typer(
    name="clinic-wa",
    help="Patient assistant and operator console for the fictional Clinica Dental Ceibo.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def main() -> None:
    """Patient assistant and operator console for the fictional Clinica Dental Ceibo."""


@app.command()
def version(
    as_json: bool = typer.Option(False, "--json", help="Print the version as JSON."),
) -> None:
    """Print the CLI name and version."""
    if as_json:
        typer.echo(json.dumps({"name": "clinic-wa", "version": __version__}))
        return
    typer.echo(f"clinic-wa {__version__}")
