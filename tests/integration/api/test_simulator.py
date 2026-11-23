"""Simulator channel routes and end-to-end conversation pipeline (S38/D24)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_simulator_catalog_routes(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        personas = await client.get("/api/v1/channels/simulator/personas")
        assert personas.status_code == 200
        items = personas.json()["items"]
        assert len(items) == 10
        assert items[-1]["id"] == "new"
        assert items[-1]["phone"].startswith("+593 99 000 2")
        scenarios = await client.get("/api/v1/channels/simulator/scenarios")
        assert scenarios.status_code == 200
        assert len(scenarios.json()["items"]) == 7
        presets = await client.get("/api/v1/channels/simulator/media-presets")
        assert presets.status_code == 200
        payload = presets.json()
        assert {item["id"] for item in payload["voice"]} >= {"voz_horarios", "voz_larga"}
        assert {item["kind"] for item in payload["files"]} == {"image", "sticker", "document"}
        assert len(payload["location"]) == 3


async def test_simulator_message_greeting_and_faq(api_env: ApiEnv) -> None:
    response = await api_env.send("Hola, ¿cuánto cuesta una limpieza?", scenario_id="demo_booking")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["conversation_id"].startswith("conv_")
    assert payload["status"] == "bot"
    assert len(payload["replies"]) == 1
    text = payload["replies"][0]["text"]
    assert (
        "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales" in text
    )
    assert "asistente virtual" in text
    assert "40.00" in text
    assert any(event["type"] == "toolcall" for event in payload["events"])
    assert payload["conversation"]["patient"] is None or payload["conversation"]["patient"]["id"]


async def test_simulator_duplicate_and_media(api_env: ApiEnv) -> None:
    first = await api_env.send(
        "Hola", client_message_id="fixed-message-id", scenario_id="demo_booking"
    )
    assert first.status_code == 200
    duplicate = await api_env.send(
        "Hola", client_message_id="fixed-message-id", scenario_id="demo_booking"
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["replies"] == []

    voice = await api_env.send(
        None,
        phone="+593 99 000 1006",
        attachment={"kind": "voice", "preset_id": "voz_horarios"},
        scenario_id="free",
    )
    assert voice.status_code == 200, voice.text
    voice_text = voice.json()["replies"][0]["text"].lower()
    assert "solo puedo procesar texto" not in voice_text
    assert voice_text

    image = await api_env.send(
        None,
        phone="+593 99 000 1004",
        attachment={"kind": "image", "preset_id": "imagen_receta"},
    )
    assert image.status_code == 200
    assert "solo puedo procesar texto y notas de voz" in image.json()["replies"][0]["text"]


async def test_simulator_reset(api_env: ApiEnv) -> None:
    await api_env.send("Hola", phone="+593 99 000 1002", scenario_id="free")
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        reset = await client.post(
            "/api/v1/channels/simulator/reset", json={"phone": "+593 99 000 1002"}
        )
        assert reset.status_code == 204
        conversations = await client.get("/api/v1/conversations")
        assert conversations.status_code == 200
        assert all(
            item["external_chat_id"] != "sim:593990001002" or item["status"] == "closed"
            for item in conversations.json()["items"]
        )
