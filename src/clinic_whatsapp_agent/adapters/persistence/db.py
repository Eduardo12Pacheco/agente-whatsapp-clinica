"""SQLite engine, session factory, UTC type and Alembic runner (D7).

SQLite is configured as a single-writer store: every connection disables
pysqlite's implicit transaction handling and every transaction starts with
``BEGIN IMMEDIATE`` so concurrent writers queue instead of failing late with
``database is locked``. Blocking SQLAlchemy calls always run through a worker
thread at the repository boundary.
"""

from __future__ import annotations

import importlib.resources
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, String, create_engine, event
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

__all__ = [
    "Base",
    "UtcDate",
    "UtcDateTime",
    "alembic_config",
    "create_all",
    "make_engine",
    "make_session_factory",
    "upgrade",
]


class Base(DeclarativeBase):
    """Declarative base for every business table."""


class UtcDateTime(TypeDecorator[datetime]):
    """Store timezone-aware timestamps as ISO-8601 UTC text (D7).

    SQLite has no native timestamp type; text keeps the value human-readable,
    lexicographically sortable and stable across platforms. Naive values are
    rejected so a missing timezone can never silently shift a demo clock.
    """

    impl = String(32)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> str | None:
        del dialect
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("UtcDateTime requires a timezone-aware datetime")
        return value.astimezone(UTC).isoformat()

    def process_result_value(self, value: str | None, dialect: Dialect) -> datetime | None:
        del dialect
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)


class UtcDate(TypeDecorator[date]):
    """Store business dates as ISO-8601 text."""

    impl = String(10)
    cache_ok = True

    def process_bind_param(self, value: date | None, dialect: Dialect) -> str | None:
        del dialect
        return value.isoformat() if value is not None else None

    def process_result_value(self, value: str | None, dialect: Dialect) -> date | None:
        del dialect
        return date.fromisoformat(value) if value is not None else None


def make_engine(path: str | Path) -> Engine:
    """Create a configured SQLite engine for ``path`` (WAL, foreign keys, immediate)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{target}",
        connect_args={"check_same_thread": False},
        pool_size=5,
        max_overflow=5,
    )
    _configure_engine(engine)
    return engine


def _configure_engine(engine: Engine) -> None:
    """Attach the PRAGMA and transaction-start listeners to ``engine``."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(connection: Any) -> None:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory configured with ``expire_on_commit=False``."""
    return sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def create_all(engine: Engine) -> None:
    """Create every table (used by focused repository tests)."""
    from clinic_whatsapp_agent.adapters.persistence.tables import (  # noqa: PLC0415
        Base as TablesBase,
    )

    TablesBase.metadata.create_all(engine)


def _migrations_location() -> str:
    """Return the packaged Alembic script directory as a filesystem path."""
    resource = importlib.resources.files("clinic_whatsapp_agent.adapters.persistence").joinpath(
        "migrations"
    )
    return str(resource)


def upgrade(path: str | Path) -> None:
    """Run ``alembic upgrade head`` against the SQLite database at ``path``."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    config = Config()
    config.set_main_option("script_location", _migrations_location())
    config.set_main_option("sqlalchemy.url", f"sqlite:///{target}")
    command.upgrade(config, "head")


def alembic_config(path: str | Path) -> Config:
    """Build the programmatic Alembic config used by tests and migrations."""
    config = Config()
    config.set_main_option("script_location", _migrations_location())
    config.set_main_option("sqlalchemy.url", f"sqlite:///{Path(path)}")
    return config


def ensure_engine_callbacks(engine: Engine) -> None:
    """Public hook kept for adapters that build an engine themselves."""
    _configure_engine(engine)
