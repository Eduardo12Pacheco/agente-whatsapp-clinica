"""Settings, model swap, data, users and clock administration routes (D24)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_settings_are_admin_only_and_never_echo_secrets(api_env: ApiEnv) -> None:
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        settings = await admin.get("/api/v1/settings")
        assert settings.status_code == 200
        payload = settings.json()
        assert payload["model"]["provider"] == "fake"
        assert payload["model"]["openai_key_configured"] is False
        assert payload["clock"]["mode"] == "frozen"
        assert payload["about"]["version"]
        assert "api_key" not in str(payload)

        stored = await admin.put(
            "/api/v1/settings/openai-key", json={"api_key": "sk-test-secret-1234567890"}
        )
        assert stored.status_code == 200
        assert stored.json() == {"configured": True}
        refreshed = await admin.get("/api/v1/settings")
        assert refreshed.json()["model"]["openai_key_configured"] is True
        assert "sk-test-secret" not in refreshed.text
        assert "sk-test-secret" not in str(await api_env.container.settings_store.get_all())

        updated = await admin.put(
            "/api/v1/settings/model",
            json={"provider": "fake", "chat_model": "fake-scripted-v2"},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["model"]["chat_model"] == "fake-scripted-v2"
        assert any(
            item.event == "settings.changed"
            for item in await api_env.container.deps.audit.list(event="settings.changed")
        )

        probe = await admin.post("/api/v1/settings/model/test")
        assert probe.status_code == 200
        assert probe.json()["ok"] is True
        assert probe.json()["latency_ms"] >= 0

    for role in ("recepcion", "clinician"):
        async with api_env.client() as forbidden_client:
            await api_env.login(forbidden_client, role)
            response = await forbidden_client.get("/api/v1/settings")
            assert response.status_code == 403


async def test_data_seed_and_export(api_env: ApiEnv) -> None:
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        seeded = await admin.post("/api/v1/settings/data/seed", json={"reset": False})
        assert seeded.status_code == 200, seeded.text
        counts = seeded.json()["counts"]
        assert counts["patients"] == 60
        assert counts["appointments"] == 90
        exported = await admin.post("/api/v1/settings/data/export")
        assert exported.status_code == 200
        assert exported.headers["content-disposition"].startswith("attachment")
        payload = exported.json()
        assert payload["schema"] == "clinic-wa.export/v1"
        assert len(payload["patients"]) == 60
        assert payload["appointments"]
        # P3 clinical fields are never part of the export.
        serialised = str(payload)
        assert "Alergia a la penicilina" not in serialised
        assert "last_diagnosis" not in serialised


async def test_users_crud(api_env: ApiEnv) -> None:
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        listing = await admin.get("/api/v1/users")
        assert listing.status_code == 200
        assert {item["username"] for item in listing.json()["items"]} >= {
            "recepcion",
            "clinician",
            "admin",
        }
        created = await admin.post(
            "/api/v1/users",
            json={"username": "nuevo.recepcion", "role": "recepcion", "password": "otra-clave-123"},
        )
        assert created.status_code == 200, created.text
        user = created.json()
        assert user["username"] == "nuevo.recepcion"
        assert "password" not in user
        assert "password_hash" not in user
        duplicate = await admin.post(
            "/api/v1/users",
            json={"username": "nuevo.recepcion", "role": "recepcion", "password": "otra-clave-123"},
        )
        assert duplicate.status_code == 409
        patched = await admin.patch(
            f"/api/v1/users/{user['id']}", json={"role": "clinician", "disabled": True}
        )
        assert patched.status_code == 200
        assert patched.json()["role"] == "clinician"
        assert patched.json()["disabled"] is True
        missing = await admin.patch("/api/v1/users/usr_missing", json={"disabled": True})
        assert missing.status_code == 404

    async with api_env.client() as reception:
        await api_env.login(reception, "recepcion")
        forbidden = await reception.get("/api/v1/users")
        assert forbidden.status_code == 403


async def test_clock_routes(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        clock = await client.get("/api/v1/clock")
        assert clock.status_code == 200
        assert clock.json()["mode"] == "frozen"
        before = clock.json()["now"]
        forbidden = await client.post("/api/v1/clock/advance", json={"minutes": 60})
        assert forbidden.status_code == 403
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        advanced = await admin.post("/api/v1/clock/advance", json={"minutes": 60})
        assert advanced.status_code == 200
        assert advanced.json()["now"] > before
        reset = await admin.post("/api/v1/clock/reset")
        assert reset.status_code == 400
        assert reset.json()["error"]["code"] == "clock_not_adjustable"
