"""Persisted runtime settings overrides for the Ajustes screen (D24/D33).

Only non-secret values are stored here; the OpenAI key lives in the 0600
``SecretStore`` and is never written to the business database.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import select

from clinic_whatsapp_agent.adapters.persistence.tables import SettingsOverrideTable

__all__ = ["SqlSettingsStore"]


class SqlSettingsStore:
    """Read and write the ``settings_overrides`` key/value table."""

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    async def get_all(self) -> dict[str, Any]:
        """Return every override as one JSON object."""

        def body() -> dict[str, Any]:
            with self._session_factory() as session:
                rows = session.scalars(select(SettingsOverrideTable)).all()
                merged: dict[str, Any] = {}
                for row in rows:
                    try:
                        merged[row.key] = json.loads(row.value)
                    except ValueError:
                        merged[row.key] = row.value
                return merged

        return await asyncio.to_thread(body)

    async def set_many(
        self,
        values: Mapping[str, Any],
        *,
        updated_by: str,
        now: datetime,
    ) -> dict[str, Any]:
        """Upsert the given keys and return the resulting override map."""

        def body() -> dict[str, Any]:
            with self._session_factory() as session:
                for key, value in values.items():
                    row = session.get(SettingsOverrideTable, key)
                    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False)
                    if row is None:
                        session.add(
                            SettingsOverrideTable(
                                key=key,
                                value=encoded,
                                updated_at=now,
                                updated_by=updated_by,
                            )
                        )
                    else:
                        row.value = encoded
                        row.updated_at = now
                        row.updated_by = updated_by
                session.commit()
                rows = session.scalars(select(SettingsOverrideTable)).all()
                return {
                    item.key: json.loads(item.value) if _looks_json(item.value) else item.value
                    for item in rows
                }

        return await asyncio.to_thread(body)

    async def delete(self, key: str) -> None:
        """Remove one override (used when a value returns to its default)."""

        def body() -> None:
            with self._session_factory() as session:
                row = session.get(SettingsOverrideTable, key)
                if row is not None:
                    session.delete(row)
                    session.commit()

        await asyncio.to_thread(body)


def _looks_json(value: str) -> bool:
    try:
        json.loads(value)
    except ValueError:
        return False
    return True
