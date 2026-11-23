"""Append-only, hash-chained audit log (D25/S56).

Every row's hash covers the previous hash plus the canonical JSON of the row,
so editing, deleting or reordering rows breaks the chain and ``verify()``
reports the first broken sequence number. SQLite triggers additionally reject
``UPDATE``/``DELETE`` as defence in depth.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, func, insert, select

from clinic_whatsapp_agent.adapters.persistence.tables import AuditLogTable
from clinic_whatsapp_agent.application.dto import (
    AuditEntry,
    AuditEvent,
    AuditStatus,
)

__all__ = ["GENESIS_HASH", "HashChainedAuditLog", "canonical_json"]

GENESIS_HASH = "0" * 64
_HASH_COLUMNS = frozenset({"prev_hash", "hash"})


def canonical_json(payload: dict[str, Any]) -> str:
    """Serialise ``payload`` canonically for hashing (D25)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash_payload(prev_hash: str, payload: dict[str, Any]) -> str:
    material = prev_hash + canonical_json(payload)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _payload(  # noqa: PLR0913 - explicit canonical row fields
    *,
    seq: int,
    ts: str,
    actor_type: str,
    actor_id: str,
    event: str,
    conversation_id: str | None,
    target: str | None,
    details: dict[str, Any],
) -> dict[str, Any]:
    return {
        "seq": seq,
        "ts": ts,
        "actor_type": actor_type,
        "actor_id": actor_id,
        "event": event,
        "conversation_id": conversation_id,
        "target": target,
        "details": details,
    }


def _entry(row: Any) -> AuditEntry:
    raw_details: object = json.loads(row.details)
    details = raw_details if isinstance(raw_details, dict) else {}
    return AuditEntry(
        seq=row.seq,
        ts=datetime.fromisoformat(row.ts),
        actor_type=row.actor_type,
        actor_id=row.actor_id,
        event=row.event,
        conversation_id=row.conversation_id,
        target=row.target,
        details=details,
        prev_hash=row.prev_hash,
        hash=row.hash,
    )


class HashChainedAuditLog:
    """SQLite audit log with a process-wide append lock and an immediate transaction."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._lock = threading.Lock()

    def append_sync(self, event: AuditEvent) -> AuditEntry:
        """Append one event synchronously; safe across threads of this process."""
        timestamp = event.ts.astimezone(UTC).isoformat()
        with self._lock, self._engine.begin() as connection:
            last = connection.execute(
                select(AuditLogTable.seq, AuditLogTable.hash)
                .order_by(AuditLogTable.seq.desc())
                .limit(1)
            ).first()
            seq = 1 if last is None else int(last.seq) + 1
            prev_hash = GENESIS_HASH if last is None else str(last.hash)
            payload = _payload(
                seq=seq,
                ts=timestamp,
                actor_type=event.actor_type,
                actor_id=event.actor_id,
                event=event.event,
                conversation_id=event.conversation_id,
                target=event.target,
                details=event.details,
            )
            digest = _hash_payload(prev_hash, payload)
            connection.execute(
                insert(AuditLogTable).values(
                    seq=seq,
                    ts=timestamp,
                    actor_type=event.actor_type,
                    actor_id=event.actor_id,
                    event=event.event,
                    conversation_id=event.conversation_id,
                    target=event.target,
                    details=canonical_json(event.details),
                    prev_hash=prev_hash,
                    hash=digest,
                )
            )
        return AuditEntry(
            seq=seq,
            ts=datetime.fromisoformat(timestamp),
            actor_type=event.actor_type,
            actor_id=event.actor_id,
            event=event.event,
            conversation_id=event.conversation_id,
            target=event.target,
            details=dict(event.details),
            prev_hash=prev_hash,
            hash=digest,
        )

    async def append(self, event: AuditEvent) -> AuditEntry:
        """Async port wrapper (the actual write is short and CPU-bound)."""
        return await asyncio.to_thread(self.append_sync, event)

    def _high_water(self) -> int:
        with self._engine.connect() as connection:
            row = connection.exec_driver_sql(
                "SELECT seq FROM sqlite_sequence WHERE name = 'audit_log'"
            ).first()
        return int(row[0]) if row is not None else 0

    def verify_sync(self) -> AuditStatus:  # noqa: PLR0911 - one return per chain defect
        """Recompute the chain and report the first broken sequence (if any)."""
        with self._engine.connect() as connection:
            rows = connection.execute(select(AuditLogTable).order_by(AuditLogTable.seq.asc())).all()
        high_water = self._high_water()
        if not rows:
            if high_water:
                return AuditStatus(
                    ok=False,
                    count=0,
                    first_broken_seq=1,
                    reason="audit rows are missing",
                )
            return AuditStatus(ok=True, count=0)

        prev_hash = GENESIS_HASH
        expected_seq = 1
        for row in rows:
            if int(row.seq) != expected_seq:
                return AuditStatus(
                    ok=False,
                    count=len(rows),
                    first_broken_seq=expected_seq,
                    reason="sequence gap: a row is missing",
                )
            if row.prev_hash != prev_hash:
                return AuditStatus(
                    ok=False,
                    count=len(rows),
                    first_broken_seq=int(row.seq),
                    reason="previous-hash mismatch",
                )
            raw_details: object = json.loads(row.details)
            details = raw_details if isinstance(raw_details, dict) else {}
            payload = _payload(
                seq=int(row.seq),
                ts=row.ts,
                actor_type=row.actor_type,
                actor_id=row.actor_id,
                event=row.event,
                conversation_id=row.conversation_id,
                target=row.target,
                details=details,
            )
            if _hash_payload(prev_hash, payload) != row.hash:
                return AuditStatus(
                    ok=False,
                    count=len(rows),
                    first_broken_seq=int(row.seq),
                    reason="row hash mismatch: the row was edited",
                )
            prev_hash = row.hash
            expected_seq += 1

        if len(rows) < high_water:
            return AuditStatus(
                ok=False,
                count=len(rows),
                first_broken_seq=len(rows) + 1,
                reason="audit rows are missing",
            )
        return AuditStatus(ok=True, count=len(rows))

    async def verify(self) -> AuditStatus:
        """Async port wrapper for :meth:`verify_sync`."""
        return await asyncio.to_thread(self.verify_sync)

    def list_sync(
        self,
        *,
        event: str | None = None,
        conversation_id: str | None = None,
        actor: str | None = None,
        limit: int = 100,
        before_seq: int | None = None,
    ) -> list[AuditEntry]:
        """Return audit entries, newest first, with optional filters."""
        statement = select(AuditLogTable)
        if event is not None:
            statement = statement.where(AuditLogTable.event == event)
        if conversation_id is not None:
            statement = statement.where(AuditLogTable.conversation_id == conversation_id)
        if actor is not None:
            statement = statement.where(AuditLogTable.actor_id == actor)
        if before_seq is not None:
            statement = statement.where(AuditLogTable.seq < before_seq)
        with self._engine.connect() as connection:
            rows = connection.execute(
                statement.order_by(AuditLogTable.seq.desc()).limit(limit)
            ).all()
        return [_entry(row) for row in rows]

    async def list(
        self,
        *,
        event: str | None = None,
        conversation_id: str | None = None,
        actor: str | None = None,
        limit: int = 100,
        before_seq: int | None = None,
    ) -> list[AuditEntry]:
        """Async port wrapper for :meth:`list_sync`."""
        return await asyncio.to_thread(
            self.list_sync,
            event=event,
            conversation_id=conversation_id,
            actor=actor,
            limit=limit,
            before_seq=before_seq,
        )

    def count_sync(self) -> int:
        """Return the number of persisted audit rows."""
        with self._engine.connect() as connection:
            return int(connection.scalar(select(func.count()).select_from(AuditLogTable)) or 0)

    def export_csv_sync(self, *, event: str | None = None) -> str:
        """Export filtered audit rows as CSV."""
        entries = list(reversed(self.list_sync(event=event, limit=100_000)))
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "seq",
                "ts",
                "actor_type",
                "actor_id",
                "event",
                "conversation_id",
                "target",
                "details",
                "prev_hash",
                "hash",
            ]
        )
        for entry in entries:
            writer.writerow(
                [
                    entry.seq,
                    entry.ts.isoformat(),
                    entry.actor_type,
                    entry.actor_id,
                    entry.event,
                    entry.conversation_id or "",
                    entry.target or "",
                    canonical_json(entry.details),
                    entry.prev_hash,
                    entry.hash,
                ]
            )
        return output.getvalue()
