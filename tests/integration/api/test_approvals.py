"""Approval inbox routes and graph resume via the API (S20/D24)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from clinic_whatsapp_agent.domain.models import AppointmentStatus
from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration

_PHONE = "+593 99 000 1001"


async def _request_cancellation(api_env: ApiEnv) -> str:
    for text in (
        "Hola, quiero consultar mis citas",
        "Mi cédula es la de mi registro",
        "Quiero cancelar mi cita",
    ):
        response = await api_env.send(text, phone=_PHONE, scenario_id="demo_policy")
        assert response.status_code == 200, response.text
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        pending = await client.get("/api/v1/approvals", params={"status": "pending"})
        assert pending.status_code == 200
        items = pending.json()["items"]
        assert len(items) == 1
        approval = items[0]
        assert approval["rule"] == "cancel_lt_24h"
        assert approval["risk"] == "high"
        assert approval["tool"] == "cancel_appointment"
        assert "Cancelar cita del 2 dic 10:00" in approval["description"]
        return str(approval["id"])


async def test_approve_cancellation(api_env: ApiEnv) -> None:
    approval_id = await _request_cancellation(api_env)
    patient_appointments = await api_env.container.deps.appointments.list_for_patient(
        "P0001", now=api_env.clock.now()
    )
    target = patient_appointments[0]
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        response = await client.post(f"/api/v1/approvals/{approval_id}/approve")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["approval"]["status"] == "approved"
        assert payload["conversation"]["status"] == "bot"
        assert any("cancelada" in reply["text"].lower() for reply in payload["replies"])
        updated = await api_env.container.deps.appointments.get(target.id)
        assert updated is not None
        assert updated.status.value == "cancelled"


async def test_approve_expired_approval_is_refused_and_keeps_appointment(
    api_env: ApiEnv,
) -> None:
    approval_id = await _request_cancellation(api_env)
    appointments = await api_env.container.deps.appointments.list_for_patient(
        "P0001", now=api_env.clock.now()
    )
    target = appointments[0]
    api_env.clock.advance(timedelta(minutes=16))

    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        response = await client.post(f"/api/v1/approvals/{approval_id}/approve")
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "approval_already_decided"

    row = await api_env.container.deps.approvals.get(approval_id)
    assert row is not None
    assert row.status == "expired"
    updated = await api_env.container.deps.appointments.get(target.id)
    assert updated is not None
    assert updated.status is AppointmentStatus.SCHEDULED

    events = [entry.event for entry in await api_env.container.deps.audit.list(limit=1000)]
    assert "approval.expired" in events
    assert "approval.approved" not in events


async def test_reject_keeps_appointment(api_env: ApiEnv) -> None:
    approval_id = await _request_cancellation(api_env)
    appointments = await api_env.container.deps.appointments.list_for_patient(
        "P0001", now=api_env.clock.now()
    )
    target = appointments[0]
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        missing_reason = await client.post(f"/api/v1/approvals/{approval_id}/reject", json={})
        assert missing_reason.status_code == 422
        response = await client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            json={"reason": "La paciente reagendó por teléfono."},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["approval"]["status"] == "rejected"
        assert payload["approval"]["reason"] == "La paciente reagendó por teléfono."
        updated = await api_env.container.deps.appointments.get(target.id)
        assert updated is not None
        assert updated.status.value == "scheduled"
