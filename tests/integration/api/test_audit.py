"""Audit listing, verification and CSV export routes (S56/D24)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_audit_list_and_verify(api_env: ApiEnv) -> None:
    await api_env.send("Hola", phone="+593 99 000 1009", scenario_id="free")
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        listing = await admin.get("/api/v1/audit", params={"limit": 20})
        assert listing.status_code == 200
        items = listing.json()["items"]
        assert items
        assert any(item["event"] == "message.inbound" for item in items)
        filtered = await admin.get("/api/v1/audit", params={"event": "conversation.created"})
        assert filtered.status_code == 200
        assert all(item["event"] == "conversation.created" for item in filtered.json()["items"])

        verify = await admin.get("/api/v1/audit/verify")
        assert verify.status_code == 200
        assert verify.json()["ok"] is True
        count = verify.json()["count"]

        export = await admin.get("/api/v1/audit/export.csv")
        assert export.status_code == 200
        assert export.headers["content-type"].startswith("text/csv")
        assert "seq,ts,actor_type" in export.text
        assert len(export.text.strip().splitlines()) == count + 1

        with api_env.container.engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER IF EXISTS audit_log_no_update")
            connection.execute(text("UPDATE audit_log SET details='{}' WHERE seq=1"))
        broken = await admin.get("/api/v1/audit/verify")
        assert broken.status_code == 200
        assert broken.json()["ok"] is False
        assert broken.json()["first_broken_seq"] == 1


async def test_audit_verify_is_admin_only(api_env: ApiEnv) -> None:
    for role in ("recepcion", "clinician"):
        async with api_env.client() as client:
            await api_env.login(client, role)
            response = await client.get("/api/v1/audit/verify")
            assert response.status_code == 403
            export = await client.get("/api/v1/audit/export.csv")
            assert export.status_code == 403
