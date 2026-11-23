"""Fixtures for persistence tests: a migrated SQLite database and helpers."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Create an empty SQLite database at ``head``."""
    path = tmp_path / "clinic.sqlite"
    upgrade(path)
    return path


@pytest.fixture
def engine(db_path: Path) -> Iterator[Engine]:
    """Return a configured engine over the migrated database."""
    database = make_engine(db_path)
    try:
        yield database
    finally:
        database.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory bound to the test engine."""
    return make_session_factory(engine)


@pytest.fixture
def audit(engine: Engine) -> HashChainedAuditLog:
    """Return a hash-chained audit log over the test database."""
    return HashChainedAuditLog(engine)
