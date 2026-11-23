"""``clinic-wa users``: local operator account administration (D24/D33)."""

from __future__ import annotations

import asyncio
import random
from datetime import UTC, datetime
from pathlib import Path

import typer
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.repositories import SqlUserRepository
from clinic_whatsapp_agent.application.dto import User
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["users_app"]

users_app = typer.Typer(
    name="users",
    help="Create, list, reset or disable local operator accounts.",
    no_args_is_help=True,
)
_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_ROLES = {"recepcion", "clinician", "admin"}


def _open(home: Path | None) -> tuple[Engine, sessionmaker[Session]]:
    data_dir = Path(home) if home is not None else Settings().home
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "clinic.sqlite"
    upgrade(database)
    engine = make_engine(database)
    return engine, make_session_factory(engine)


def _repo(session_factory: sessionmaker[Session]) -> SqlUserRepository:
    return SqlUserRepository(session_factory)


@users_app.command("list")
def list_users(
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON."),
) -> None:
    """List usernames and roles (never password hashes)."""
    from clinic_whatsapp_agent.adapters.api.schemas import user_payload  # noqa: PLC0415

    _engine, session_factory = _open(home)
    try:
        rows = asyncio.run(_repo(session_factory).list())
    finally:
        _engine.dispose()
    if as_json:
        import json  # noqa: PLC0415

        typer.echo(json.dumps([user_payload(item) for item in rows], ensure_ascii=False))
        return
    if not rows:
        typer.echo("No users.")
        return
    for user in rows:
        state = "disabled" if user.disabled else "active"
        typer.echo(f"{user.username}\t{user.role}\t{state}")


@users_app.command("create")
def create_user(
    username: str = typer.Argument(..., help="Login name (lowercase)."),
    role: str = typer.Option("recepcion", "--role", help="recepcion, clinician or admin."),
    password: str | None = typer.Option(None, "--password", help="Password (prompted if omitted)."),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Create one local operator account."""
    if role not in _ROLES:
        raise typer.BadParameter(f"--role must be one of {sorted(_ROLES)}")
    secret = password or typer.prompt("Password", hide_input=True, confirmation_prompt=True)
    if len(secret) < 8:
        raise typer.BadParameter("password must have at least 8 characters")
    engine, session_factory = _open(home)
    try:
        repo = _repo(session_factory)
        if asyncio.run(repo.find_by_username(username)) is not None:
            typer.echo(f"User {username} already exists.", err=True)
            raise typer.Exit(code=1)
        created = User(
            id=new_id("usr", datetime.now(UTC), _RNG),
            username=username,
            password_hash=hash_password(secret),
            role=role,
            created_at=datetime.now(UTC),
        )
        asyncio.run(repo.create(created))
    finally:
        engine.dispose()
    typer.echo(f"Created user {username} with role {role}.")


@users_app.command("reset-password")
def reset_password(
    username: str = typer.Argument(..., help="Login name."),
    password: str | None = typer.Option(
        None, "--password", help="New password (prompted if omitted)."
    ),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Replace a user's password hash."""
    secret = password or typer.prompt("New password", hide_input=True, confirmation_prompt=True)
    if len(secret) < 8:
        raise typer.BadParameter("password must have at least 8 characters")
    engine, session_factory = _open(home)
    try:
        repo = _repo(session_factory)
        user = asyncio.run(repo.find_by_username(username))
        if user is None:
            typer.echo(f"User {username} not found.", err=True)
            raise typer.Exit(code=1)
        from dataclasses import replace  # noqa: PLC0415

        asyncio.run(repo.update(replace(user, password_hash=hash_password(secret))))
    finally:
        engine.dispose()
    typer.echo(f"Password updated for {username}.")


@users_app.command("disable")
def disable_user(
    username: str = typer.Argument(..., help="Login name."),
    enable: bool = typer.Option(False, "--enable", help="Re-enable the account instead."),
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
) -> None:
    """Disable (or re-enable) a local account."""
    engine, session_factory = _open(home)
    try:
        repo = _repo(session_factory)
        user = asyncio.run(repo.find_by_username(username))
        if user is None:
            typer.echo(f"User {username} not found.", err=True)
            raise typer.Exit(code=1)
        from dataclasses import replace  # noqa: PLC0415

        asyncio.run(repo.update(replace(user, disabled=not enable)))
    finally:
        engine.dispose()
    typer.echo(f"{'Enabled' if enable else 'Disabled'} user {username}.")
