"""Patient list/detail, clinician P3 access and LOPDP erasure routes (D24)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_patient_search_and_detail(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        listing = await client.get("/api/v1/patients", params={"q": "Ortiz"})
        assert listing.status_code == 200
        items = listing.json()["items"]
        assert any(item["id"] == "P0001" for item in items)
        p0001 = next(item for item in items if item["id"] == "P0001")
        assert p0001["appointment_count"] >= 1
        assert p0001["next_appointment"]["start_at"]
        assert p0001["next_appointment"]["service_name"]
        detail = await client.get("/api/v1/patients/P0001")
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["patient"]["full_name"].startswith("María Fernanda")
        assert payload["patient"]["cedula"].startswith("28")
        assert payload["consent"]["lopdp_at"]
        assert payload["appointments"]
        first = payload["appointments"][0]
        assert first["service_name"]
        assert first["practitioner_name"]
        assert first["branch_name"]
        missing = await client.get("/api/v1/patients/P9999")
        assert missing.status_code == 404


async def test_clinical_record_is_clinician_only_and_audited(api_env: ApiEnv) -> None:
    async with api_env.client() as clinician:
        await api_env.login(clinician, "clinician")
        clinical = await clinician.get("/api/v1/patients/P0001/clinical")
        assert clinical.status_code == 200
        payload = clinical.json()
        assert payload["patient_id"] == "P0001"
        assert payload["allergies"]
        assert payload["last_diagnosis"]
    async with api_env.client() as reception:
        await api_env.login(reception, "recepcion")
        forbidden = await reception.get("/api/v1/patients/P0001/clinical")
        assert forbidden.status_code == 403
        assert forbidden.json()["error"]["code"] == "forbidden"
    async with api_env.client() as admin_client:
        await api_env.login(admin_client, "admin")
        forbidden = await admin_client.get("/api/v1/patients/P0001/clinical")
        assert forbidden.status_code == 403
    audit = await api_env.container.deps.audit.list(event="clinical.viewed")
    assert audit
    assert audit[0].target == "P0001"
    serialised = str(clinical.json())
    assert "CANARY" not in serialised


async def test_admin_erase_requires_confirmation(api_env: ApiEnv) -> None:
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        mismatch = await admin.post("/api/v1/patients/P0003/erase", json={"confirm_id": "P0004"})
        assert mismatch.status_code == 400
        assert mismatch.json()["error"]["code"] == "confirmation_mismatch"
        erased = await admin.post("/api/v1/patients/P0003/erase", json={"confirm_id": "P0003"})
        assert erased.status_code == 200, erased.text
        payload = erased.json()
        assert payload["patient_id"] == "P0003"
        assert payload["erased_at"]
        patient = await api_env.container.deps.patients.get("P0003")
        assert patient is not None
        assert patient.full_name == "[anonimizado]"
    async with api_env.client() as reception:
        await api_env.login(reception, "recepcion")
        forbidden = await reception.post(
            "/api/v1/patients/P0004/erase", json={"confirm_id": "P0004"}
        )
        assert forbidden.status_code == 403
    audit = await api_env.container.deps.audit.list(event="privacy.erased")
    assert audit
    assert audit[0].target == "P0003"
