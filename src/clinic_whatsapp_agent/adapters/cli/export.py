"""``clinic-wa export openapi``: write or check the committed OpenAPI document."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from clinic_whatsapp_agent.adapters.api.app import create_app

__all__ = ["export_app"]

export_app = typer.Typer(
    name="export",
    help="Export generated interface documents.",
    no_args_is_help=True,
)
_DEFAULT = Path("docs/openapi.json")


@export_app.callback()
def main() -> None:
    """Export generated interface documents."""


def render_openapi() -> str:
    """Render the API schema deterministically for the committed document."""
    app = create_app(None)
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


@export_app.command("openapi")
def export_openapi(
    path: Path = typer.Option(_DEFAULT, "--path", help="Target OpenAPI JSON path."),
    check: bool = typer.Option(False, "--check", help="Fail when the file drifts."),
) -> None:
    """Write ``docs/openapi.json`` or compare it with the live app schema."""
    rendered = render_openapi()
    if check:
        if not path.is_file():
            typer.echo(f"Missing {path}; run `clinic-wa export openapi`.", err=True)
            raise typer.Exit(code=1)
        current = json.loads(path.read_text(encoding="utf-8"))
        expected = json.loads(rendered)
        if current != expected:
            typer.echo(f"{path} is out of date; run `clinic-wa export openapi`.", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"{path} is up to date")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    typer.echo(f"Wrote {path}")
