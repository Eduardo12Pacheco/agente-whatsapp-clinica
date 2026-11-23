"""D7/D25: programmatic Alembic upgrade matches the SQLAlchemy models exactly."""

from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from clinic_whatsapp_agent.adapters.persistence.db import make_engine, upgrade
from clinic_whatsapp_agent.adapters.persistence.tables import Base


def test_migrations_match_models(tmp_path: Path) -> None:
    path = tmp_path / "migrated.sqlite"
    upgrade(path)

    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()

    assert differences == []


def test_upgrade_creates_every_table(tmp_path: Path) -> None:
    path = tmp_path / "migrated.sqlite"
    upgrade(path)

    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).all()
    engine.dispose()

    present = {row[0] for row in rows}
    assert set(Base.metadata.tables) <= present
    assert {"alembic_version", "sqlite_sequence"} <= present


def test_upgrade_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "migrated.sqlite"
    upgrade(path)
    upgrade(path)

    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
    engine.dispose()

    assert version == "0001_initial"


def test_audit_triggers_are_installed(tmp_path: Path) -> None:
    path = tmp_path / "migrated.sqlite"
    upgrade(path)

    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        names = {
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            ).all()
        }
    engine.dispose()

    assert {"audit_log_no_update", "audit_log_no_delete"} <= names


def test_engine_enables_foreign_keys_and_wal(tmp_path: Path) -> None:
    path = tmp_path / "migrated.sqlite"
    upgrade(path)

    engine = make_engine(path)
    with engine.connect() as connection:
        foreign_keys = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
        journal_mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar_one()
    engine.dispose()

    assert foreign_keys == 1
    assert str(journal_mode).lower() == "wal"
