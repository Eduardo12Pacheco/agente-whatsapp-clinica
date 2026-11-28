"""Per-turn decision chains for the operator console (T28)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def _messages(api_env: ApiEnv, conversation_id: str) -> list[dict[str, any]]:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        response = await client.get(
            f"/api/v1/conversations/{conversation_id}/messages", params={"limit": 50}
        )
        assert response.status_code == 200, response.text
        return response.json()["items"]


async def _traces(api_env: ApiEnv, conversation_id: str) -> list[dict[str, any]]:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        response = await client.get("/api/v1/traces", params={"conversation_id": conversation_id})
        assert response.status_code == 200, response.text
        return response.json()["items"]


async def test_agent_reply_meta_carries_the_turn_decision_chain(api_env: ApiEnv) -> None:
    response = await api_env.send("Hola, ¿cuánto cuesta una limpieza?", scenario_id="demo_booking")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["trace_id"].startswith("run_")
    decision = payload["decision"]
    assert decision["run_id"] == payload["trace_id"]
    assert decision["intent"] == "booking"
    assert decision["guardrail"]["route"] == "agent"
    assert any(
        tool["tool"] == "find_available_slots" and tool["decision"] == "allow"
        for tool in decision["tools"]
    )

    messages = await _messages(api_env, payload["conversation_id"])
    outbound = [message for message in messages if message["direction"] == "out"][-1]
    assert outbound["meta"]["decision"] == decision

    traces = await _traces(api_env, payload["conversation_id"])
    trace = next(item for item in traces if item["run_id"] == payload["trace_id"])
    steps = trace["steps"]
    for anchor in ("guard", "intent", "output"):
        index = decision["steps"][anchor]
        assert isinstance(index, int)
        assert 0 <= index < len(steps)
    guard = steps[decision["steps"]["guard"]]
    assert guard["node"] == "input_guard"
    assert guard["data"]["route"] == "agent"
    intent = steps[decision["steps"]["intent"]]
    assert intent["node"] == "agent"
    assert intent["data"]["intent"] == "booking"
    for tool in decision["tools"]:
        step = steps[tool["step"]]
        assert step["data"]["tool"] == tool["tool"]
        assert step["data"]["decision"] == tool["decision"]
    assert all("state fields updated" not in step["summary"] for step in steps)


async def test_approval_turn_and_resume_expose_the_same_chain(api_env: ApiEnv) -> None:
    first = await api_env.send(
        "Hola, quiero consultar mis citas", scenario_id="cancelacion_con_aprobacion"
    )
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation_id"]
    await api_env.send("Mi cédula es la de mi registro", scenario_id="cancelacion_con_aprobacion")
    third = await api_env.send("Quiero cancelar mi cita", scenario_id="cancelacion_con_aprobacion")
    assert third.status_code == 200, third.text
    payload = third.json()
    approval_id = payload["approval"]["id"]
    assert payload["approval"]["rule"] == "cancel_lt_24h"
    assert any(
        tool["tool"] == "cancel_appointment" and tool["decision"] == "approval"
        for tool in payload["decision"]["tools"]
    )
    traces = await _traces(api_env, conversation_id)
    approval_step = next(
        tool["step"] for tool in payload["decision"]["tools"] if tool["decision"] == "approval"
    )
    run = next(item for item in traces if item["run_id"] == payload["decision"]["run_id"])
    assert run["steps"][approval_step]["data"]["rule"] == "cancel_lt_24h"

    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        approved = await client.post(f"/api/v1/approvals/{approval_id}/approve")
        assert approved.status_code == 200, approved.text

    messages = await _messages(api_env, conversation_id)
    outbound = [message for message in messages if message["direction"] == "out"][-1]
    resumed = outbound["meta"]["decision"]
    assert any(
        tool["tool"] == "cancel_appointment" and tool["decision"] == "allow"
        for tool in resumed["tools"]
    )
    assert resumed["intent"] == "cancel"
