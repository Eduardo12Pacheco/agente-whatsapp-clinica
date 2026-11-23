"""``clinic-wa knowledge``: build, refresh and query both knowledge indexes (S32/S84)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import cast

import typer

from clinic_whatsapp_agent.application.ports import IndexReport, RetrievalResult
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.bootstrap import build_knowledge_service
from clinic_whatsapp_agent.config import ModelProvider, Settings

__all__ = ["knowledge_app"]

knowledge_app = typer.Typer(
    name="knowledge",
    help="Build, refresh and query the public and operator knowledge indexes.",
    no_args_is_help=True,
)

_EMBED_PROVIDERS = ("fake", "ollama", "openai")
_SCOPES = ("all", "public", "operator")


def _settings(home: Path | None, embed: str | None) -> Settings:
    provider: ModelProvider | None = cast(ModelProvider, embed) if embed is not None else None
    if home is None:
        return Settings() if provider is None else Settings(embed_provider=provider)
    if provider is None:
        return Settings(home=Path(home))
    return Settings(home=Path(home), embed_provider=provider)


def _selected_scopes(scope: str) -> tuple[str, ...]:
    if scope not in _SCOPES:
        raise typer.BadParameter(f"scope must be one of {', '.join(_SCOPES)}")
    return ("public", "operator") if scope == "all" else (scope,)


def _report_line(report: IndexReport) -> str:
    rebuilt = "rebuilt" if report.rebuilt else "unchanged"
    return (
        f"{report.scope}: documents={report.documents} chunks={report.chunks} "
        f"skipped={report.skipped_documents} "
        f"embedded_documents={report.embedded_documents} "
        f"embed_calls={report.embed_calls} ({rebuilt})"
    )


async def _run_ingest(service: KnowledgeService, scope: str) -> int:
    reports = await service.reindex()
    wanted = set(_selected_scopes(scope))
    for report in reports:
        if report.scope in wanted:
            typer.echo(_report_line(report))
    return 0


def _check_embed(value: str | None) -> None:
    if value is not None and value not in _EMBED_PROVIDERS:
        raise typer.BadParameter(f"embed must be one of {', '.join(_EMBED_PROVIDERS)}")


@knowledge_app.command("ingest")
def ingest_command(
    scope: str = typer.Option("all", "--scope", help="Index scope: all, public or operator."),
    embed: str | None = typer.Option(
        None, "--embed", help="Embeddings provider override: fake, ollama or openai."
    ),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Incrementally ingest the bundled documents into the selected scope(s)."""
    _check_embed(embed)
    _selected_scopes(scope)
    settings = _settings(home, embed)
    service = build_knowledge_service(settings)
    try:
        raise typer.Exit(code=asyncio.run(_run_ingest(service, scope)))
    finally:
        service.close()


@knowledge_app.command("reindex")
def reindex_command(
    scope: str = typer.Option("all", "--scope", help="Index scope: all, public or operator."),
    embed: str | None = typer.Option(
        None, "--embed", help="Embeddings provider override: fake, ollama or openai."
    ),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Ensure both knowledge indexes match the bundled documents."""
    _check_embed(embed)
    _selected_scopes(scope)
    settings = _settings(home, embed)
    service = build_knowledge_service(settings)
    try:
        raise typer.Exit(code=asyncio.run(_run_ingest(service, scope)))
    finally:
        service.close()


@knowledge_app.command("search")
def search_command(
    query: str = typer.Argument(..., help="Spanish question to search for."),
    scope: str = typer.Option("public", "--scope", help="Search scope: public or operator."),
    k: int = typer.Option(5, "--k", min=1, max=20, help="Number of chunks to return."),
    embed: str | None = typer.Option(
        None, "--embed", help="Embeddings provider override: fake, ollama or openai."
    ),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Search one knowledge index and print the ranked chunks."""
    _check_embed(embed)
    if scope not in ("public", "operator"):
        raise typer.BadParameter("search scope must be public or operator")
    settings = _settings(home, embed)
    service = build_knowledge_service(settings)
    try:
        result = asyncio.run(_search(service, query, scope, k))
    finally:
        service.close()
    if not result.chunks:
        typer.echo("No results.")
        return
    typer.echo(f"confidence={result.confidence:.3f} mode={result.mode}")
    for chunk in result.chunks:
        typer.echo(f"[{chunk.score:.3f}] {chunk.doc_id} :: {chunk.heading or chunk.title}")
        excerpt = " ".join(chunk.text.split())
        typer.echo(f"    {excerpt[:220]}")


async def _search(service: KnowledgeService, query: str, scope: str, k: int) -> RetrievalResult:
    if scope == "operator":
        return await service.search_operator(query, k=k)
    return await service.search_public(query, k=k)
