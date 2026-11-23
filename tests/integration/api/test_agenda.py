"""Agenda week view, appointment detail and policy/clinic catalog routes (D24)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_agenda_week_matches_seed(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        response = await client.get(
            "/api/v1/agenda", params={"week": "2026-11-30", "practitioner_id": "D01"}
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["week_start"] == "2026-11-30"
        assert len(payload["days"]) == 7
        assert payload["holidays"] == []
        target = [
            item
            for item in payload["appointments"]
            if item["patient_id"] == "P0001" and item["service_code"] == "LIM"
        ]
        assert len(target) == 1
        appointment = target[0]
        assert appointment["start_at"] == "2026-12-02T10:00:00-05:00"
        assert appointment["service_name"] == "Limpieza dental (profilaxis)"
        assert appointment["practitioner_name"] == "Dra. Valeria Mendoza"
        assert appointment["branch_name"] == "Urdesa"
        assert appointment["patient_name"].startswith("María Fernanda")
        assert all(item["practitioner_id"] == "D01" for item in payload["appointments"])

        christmas = await client.get("/api/v1/agenda", params={"week": "2026-12-21"})
        assert christmas.status_code == 200
        assert "2026-12-25" in christmas.json()["holidays"]

        detail = await client.get(f"/api/v1/appointments/{appointment['id']}")
        assert detail.status_code == 200
        assert detail.json()["id"] == appointment["id"]

        missing = await client.get("/api/v1/appointments/appt_missing")
        assert missing.status_code == 404


async def test_clinic_and_policy(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "clinician")
        clinic = await client.get("/api/v1/clinic")
        assert clinic.status_code == 200
        payload = clinic.json()
        assert payload["clinic"]["name"] == "Clínica Dental Ceibo"
        assert len(payload["branches"]) == 2
        assert len(payload["practitioners"]) == 5
        assert len(payload["services"]) == 12
        lim = next(item for item in payload["services"] if item["code"] == "LIM")
        assert lim["price_usd"] == 40.0
        assert lim["duration_min"] == 45

        policy = await client.get("/api/v1/policy")
        assert policy.status_code == 200
        policy_payload = policy.json()
        assert len(policy_payload["tools"]) == 14
        names = {item["name"] for item in policy_payload["tools"]}
        assert "cancel_appointment" in names
        assert "confirm_appointment" in names
        assert len(policy_payload["approval_rules"]) == 3
        assert [item["level"] for item in policy_payload["classification"]] == [
            "P0",
            "P1",
            "P2",
            "P3",
            "P4",
        ]
