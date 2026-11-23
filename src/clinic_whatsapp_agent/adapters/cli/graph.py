"""``clinic-wa graph``: print or drift-check the compiled graph Mermaid (S75)."""

from __future__ import annotations

from pathlib import Path

import typer

from clinic_whatsapp_agent.application.graph.builder import build_graph

__all__ = ["graph_command", "render_mermaid"]

_DOCS_PATH = Path("docs/graph.md")
_FENCE = "```"


def render_mermaid() -> str:
    """Return the Mermaid flowchart of the compiled graph (stable formatting)."""
    mermaid = build_graph().get_graph().draw_mermaid()
    return mermaid.strip() + "\n"


def _documented_mermaid(path: Path) -> str | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    start = text.find("```mermaid\n")
    if start < 0:
        return None
    start += len("```mermaid\n")
    end = text.find(_FENCE, start)
    if end < 0:
        return None
    return text[start:end]


def graph_command(
    mermaid: bool = typer.Option(False, "--mermaid", help="Print the compiled graph as Mermaid."),
    check: bool = typer.Option(
        False, "--check", help="Fail when docs/graph.md differs from the compiled graph."
    ),
    docs_path: Path = typer.Option(
        _DOCS_PATH, "--docs", help="Path of the committed Mermaid document."
    ),
) -> None:
    """Print the compiled graph Mermaid or verify the committed document."""
    rendered = render_mermaid()
    if mermaid:
        typer.echo(rendered, nl=False)
    if check:
        documented = _documented_mermaid(docs_path)
        if documented is None:
            typer.echo(f"{docs_path}: mermaid block not found", err=True)
            raise typer.Exit(code=1)
        if documented.strip() != rendered.strip():
            typer.echo(
                f"{docs_path}: graph drifted; run 'clinic-wa graph --mermaid' and update it",
                err=True,
            )
            raise typer.Exit(code=1)
        typer.echo(f"{docs_path}: up to date")
    if not mermaid and not check:
        typer.echo(rendered, nl=False)
