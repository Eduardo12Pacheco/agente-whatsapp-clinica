"""S56/D25: append-only hash-chained audit log detects every tamper shape."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.application.dto import AuditEvent

BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _event(index: int) -> AuditEvent:
    return AuditEvent(
        ts=BASE + timedelta(seconds=index),
        actor_type="system",
        actor_id="test",
        event=f"test.event.{index}",
        conversation_id="conv_1",
        target="P0001",
        details={"index": index},
    )


def _append(audit: HashChainedAuditLog, count: int = 5) -> None:
    for index in range(count):
        audit.append_sync(_event(index))


def _drop_triggers(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TRIGGER audit_log_no_update")
        connection.exec_driver_sql("DROP TRIGGER audit_log_no_delete")


def test_append_builds_a_valid_chain(audit: HashChainedAuditLog) -> None:
    _append(audit)

    status = audit.verify_sync()
    assert status.ok is True
    assert status.count == 5
    entries = list(reversed(audit.list_sync(limit=10)))
    assert [entry.seq for entry in entries] == [1, 2, 3, 4, 5]
    assert entries[0].prev_hash == "0" * 64
    assert all(entries[index].prev_hash == entries[index - 1].hash for index in range(1, 5))


def test_direct_update_and_delete_are_rejected_by_triggers(
    audit: HashChainedAuditLog, engine: Engine
) -> None:
    _append(audit)

    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.exec_driver_sql("UPDATE audit_log SET details = '{}' WHERE seq = 3")
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM audit_log WHERE seq = 3")

    assert audit.verify_sync().ok is True


def test_edited_row_reports_its_sequence(audit: HashChainedAuditLog, engine: Engine) -> None:
    _append(audit)
    _drop_triggers(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE audit_log SET details = '{\"edited\":true}' WHERE seq = 3"
        )

    status = audit.verify_sync()
    assert status.ok is False
    assert status.first_broken_seq == 3
    assert status.reason == "row hash mismatch: the row was edited"


def test_deleted_row_reports_the_missing_sequence(
    audit: HashChainedAuditLog, engine: Engine
) -> None:
    _append(audit)
    _drop_triggers(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM audit_log WHERE seq = 3")

    status = audit.verify_sync()
    assert status.ok is False
    assert status.first_broken_seq == 3
    assert status.reason == "sequence gap: a row is missing"


def test_deleted_last_row_is_detected_with_sqlite_high_water(
    audit: HashChainedAuditLog, engine: Engine
) -> None:
    _append(audit)
    _drop_triggers(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM audit_log WHERE seq = 5")

    status = audit.verify_sync()
    assert status.ok is False
    assert status.first_broken_seq == 5


def test_swapped_rows_report_the_first_swapped_sequence(
    audit: HashChainedAuditLog, engine: Engine
) -> None:
    _append(audit)
    _drop_triggers(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE audit_log SET seq = 100 WHERE seq = 2")
        connection.exec_driver_sql("UPDATE audit_log SET seq = 2 WHERE seq = 3")
        connection.exec_driver_sql("UPDATE audit_log SET seq = 3 WHERE seq = 100")

    status = audit.verify_sync()
    assert status.ok is False
    assert status.first_broken_seq == 2


def test_list_filters_and_csv_export(audit: HashChainedAuditLog, tmp_path: Path) -> None:
    _append(audit)

    assert [entry.seq for entry in audit.list_sync(event="test.event.2")] == [3]
    assert [entry.seq for entry in audit.list_sync(conversation_id="conv_1", limit=2)] == [5, 4]
    assert [entry.seq for entry in audit.list_sync(before_seq=3, limit=10)] == [2, 1]

    csv_text = audit.export_csv_sync()
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("seq,ts,actor_type")
    assert len(lines) == 6
    assert audit.count_sync() == 5
