"""Fixtures shared by the T5 unit tests: migrated and seeded SQLite databases."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.seed import seed


@pytest.fixture
def database(tmp_path: Path) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    """Create a migrated database and return its engine and session factory."""
    path = tmp_path / "clinic.sqlite"
    upgrade(path)
    engine = make_engine(path)
    try:
        yield engine, make_session_factory(engine)
    finally:
        engine.dispose()


@pytest.fixture
def seeded(database: tuple[Engine, sessionmaker[Session]]) -> tuple[Engine, sessionmaker[Session]]:
    """Seed the deterministic dataset and return the database handles."""
    engine, session_factory = database
    seed(session_factory)
    return engine, session_factory
