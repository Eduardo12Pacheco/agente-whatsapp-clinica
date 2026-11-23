"""``clinic-wa serve``: API + UI with workers and first-run user bootstrap (T13)."""

from __future__ import annotations

import asyncio
import random
import sys
import webbrowser
from pathlib import Path
from typing import cast

import typer
import uvicorn

from clinic_whatsapp_agent.adapters.api.app import create_app
from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.persistence.seed import create_demo_users
from clinic_whatsapp_agent.application.dto import User
from clinic_whatsapp_agent.bootstrap import build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["serve_command"]
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets


def _loopback(host: str) -> bool:
    return host in {"127.0.0.1", "localhost", "::1"}


async def _bootstrap_users(settings: Settings, container: object, *, demo: bool) -> None:
    """Ensure at least one operator account exists on first ``serve``."""
    from clinic_whatsapp_agent.bootstrap import Container  # noqa: PLC0415

    typed = cast("Container", container)
    users = await typed.users.list()
    if users:
        return
    if demo:
        created = await asyncio.to_thread(create_demo_users, typed.session_factory)
        for username, role, password in created:
            typer.echo(f"DEMO_USER username={username} role={role} password={password}")
        return
    password = ""
    if settings.admin_password is not None:
        password = settings.admin_password.get_secret_value()
    elif sys.stdin.isatty():
        password = typer.prompt("Admin password", hide_input=True, confirmation_prompt=True)
    if not password:
        typer.echo(
            "No users exist and no admin password was provided. "
            "Set CLINIC_ADMIN_PASSWORD or run `clinic-wa users create admin --role admin`.",
            err=True,
        )
        raise typer.Exit(code=3)
    now = typed.clock.now()
    user = User(
        id=new_id("usr", now, _ID_RNG),
        username="admin",
        password_hash=hash_password(password),
        role="admin",
        created_at=now,
    )
    await typed.users.create(user)
    typer.echo("Created admin user 'admin'.")


async def _run(settings: Settings, *, no_reminders: bool, open_browser: bool, demo: bool) -> None:
    container = await build_container(settings)
    try:
        await _bootstrap_users(settings, container, demo=demo)
        app = create_app(container, start_workers=not no_reminders)
        if open_browser:
            webbrowser.open(f"http://{settings.host}:{settings.port}/")
        config = uvicorn.Config(
            app,
            host=settings.host,
            port=settings.port,
            log_level=settings.log_level.lower(),
            access_log=False,
        )
        server = uvicorn.Server(config)
        await server.serve()
    finally:
        await container.aclose()


def serve_command(  # noqa: PLR0913 - CLI surface mirrors the plan
    host: str | None = typer.Option(None, "--host", help="Bind address (loopback by default)."),
    port: int | None = typer.Option(None, "--port", help="API and UI port (default 21000)."),
    demo: bool = typer.Option(False, "--demo", help="Demo clock, seed-if-empty and demo users."),
    fake: bool = typer.Option(
        False, "--fake", help="Deterministic fake model, embeddings and voice."
    ),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
    no_reminders: bool = typer.Option(False, "--no-reminders", help="Do not start schedulers."),
    open_browser: bool = typer.Option(False, "--open", help="Open the console in a browser."),
) -> None:
    """Serve the REST + SSE API and the operator console on one port."""
    overrides: dict[str, object] = {}
    if home is not None:
        overrides["home"] = home
    if host is not None:
        overrides["host"] = host
    if port is not None:
        overrides["port"] = port
    if demo:
        overrides["clock"] = "demo"
    if fake:
        overrides.update(
            {
                "model_provider": "fake",
                "embed_provider": "fake",
                "clock": "demo",
            }
        )
    settings = Settings(**overrides)  # type: ignore[arg-type]
    if not _loopback(settings.host):
        typer.echo(
            f"Warning: binding to {settings.host} exposes patient data beyond this machine. "
            "The default is 127.0.0.1; keep it loopback unless you understand the risk.",
            err=True,
        )
    try:
        asyncio.run(
            _run(
                settings,
                no_reminders=no_reminders,
                open_browser=open_browser,
                demo=demo or fake,
            )
        )
    except KeyboardInterrupt:
        raise typer.Exit(code=130) from None
