"""Conversation listing, detail, pagination, takeover and operator messages (S12/D24)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_conversation_list_detail_messages_and_agent_context(api_env: ApiEnv) -> None:
    created = await api_env.send(
        "Hola, ¿cuánto cuesta una limpieza?",
        phone="+593 99 000 1002",
        scenario_id="demo_booking",
    )
    assert created.status_code == 200
    conversation_id = created.json()["conversation_id"]

    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        listing = await client.get("/api/v1/conversations", params={"limit": 10})
        assert listing.status_code == 200
        payload = listing.json()
        assert any(item["id"] == conversation_id for item in payload["items"])
        assert payload["next_cursor"] is None or isinstance(payload["next_cursor"], str)

        by_status = await client.get("/api/v1/conversations", params={"status": "bot"})
        assert by_status.status_code == 200
        assert all(item["status"] == "bot" for item in by_status.json()["items"])

        search = await client.get("/api/v1/conversations", params={"q": "asistente"})
        assert search.status_code == 200
        assert any(item["id"] == conversation_id for item in search.json()["items"])

        detail = await client.get(f"/api/v1/conversations/{conversation_id}")
        assert detail.status_code == 200
        detail_payload = detail.json()
        assert detail_payload["id"] == conversation_id
        assert detail_payload["channel"] == "simulator"
        assert "verification" in detail_payload
        assert "ticket" in detail_payload
        assert "appointments" in detail_payload

        messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        assert messages.status_code == 200
        assert len(messages.json()["items"]) >= 2
        assert {item["direction"] for item in messages.json()["items"]} == {"in", "out"}

        context = await client.get(f"/api/v1/conversations/{conversation_id}/agent-context")
        assert context.status_code == 200
        context_payload = context.json()
        assert context_payload["intent"] is not None
        assert any(call["tool"] for call in context_payload["tool_calls"])
        assert context_payload["last_run_id"]

        missing = await client.get("/api/v1/conversations/conv_missing")
        assert missing.status_code == 404


async def test_takeover_operator_message_and_return(api_env: ApiEnv) -> None:
    created = await api_env.send("Hola", phone="+593 99 000 1007", scenario_id="free")
    conversation_id = created.json()["conversation_id"]
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        takeover = await client.post(f"/api/v1/conversations/{conversation_id}/takeover")
        assert takeover.status_code == 200
        assert takeover.json()["status"] == "human"
        assert takeover.json()["owner_user_id"]

        reply = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"text": "Le atiende recepción, en un momento reviso su cita."},
        )
        assert reply.status_code == 200, reply.text
        assert reply.json()["sender"] == "operator"
        assert reply.json()["body"].startswith("Le atiende")

        messages = await client.get(f"/api/v1/conversations/{conversation_id}/messages")
        assert any(item["sender"] == "operator" for item in messages.json()["items"])

        returned = await client.post(f"/api/v1/conversations/{conversation_id}/return")
        assert returned.status_code == 200
        assert returned.json()["status"] == "bot"
        assert returned.json()["owner_user_id"] is None

        read = await client.post(f"/api/v1/conversations/{conversation_id}/read")
        assert read.status_code == 204

        closed = await client.post(f"/api/v1/conversations/{conversation_id}/close")
        assert closed.status_code == 200
        assert closed.json()["status"] == "closed"


async def test_operator_message_requires_ownership(api_env: ApiEnv) -> None:
    created = await api_env.send("Hola", phone="+593 99 000 1008", scenario_id="free")
    conversation_id = created.json()["conversation_id"]
    async with api_env.client() as client:
        await api_env.login(client, "clinician")
        response = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"text": "No debería poder enviar esto."},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "not_owner"
