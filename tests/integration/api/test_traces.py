"""Trace list/detail routes with redacted payloads (S57/D24)."""

from __future__ import annotations

import re

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration

_CEDULA = re.compile(r"\b28\d{8}\b")


async def test_traces_are_listed_and_redacted(api_env: ApiEnv) -> None:
    created = await api_env.send(
        "Hola, quiero agendar una limpieza",
        phone="+593 99 000 1002",
        scenario_id="demo_booking",
    )
    conversation_id = created.json()["conversation_id"]
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        listing = await client.get("/api/v1/traces", params={"limit": 10})
        assert listing.status_code == 200
        items = listing.json()["items"]
        assert items
        assert any(item["conversation_id"] == conversation_id for item in items)
        run = next(item for item in items if item["conversation_id"] == conversation_id)
        detail = await client.get(f"/api/v1/traces/{run['run_id']}")
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["run_id"] == run["run_id"]
        assert len(payload["steps"]) >= 4
        serialised = str(payload)
        assert not _CEDULA.search(serialised)
        assert "sk-" not in serialised

        filtered = await client.get("/api/v1/traces", params={"conversation_id": conversation_id})
        assert filtered.status_code == 200
        assert all(item["conversation_id"] == conversation_id for item in filtered.json()["items"])
        missing = await client.get("/api/v1/traces/run_missing")
        assert missing.status_code == 404
