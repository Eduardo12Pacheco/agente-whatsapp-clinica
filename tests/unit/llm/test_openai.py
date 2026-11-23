"""OpenAI chat adapter: lazy optional dependency, key handling, respx round trips."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from clinic_whatsapp_agent.adapters.llm.openai import (
    MissingApiKey,
    OpenAIChatModelAdapter,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "openai"
BASE = "https://api.openai.com/v1"
KEY = "sk-" + "q" * 24


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_describe_and_repr_hide_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    adapter = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE)
    info = adapter.describe()
    assert info.provider == "openai"
    assert info.model == "gpt-6-luna"
    assert info.base_url == BASE
    assert KEY not in repr(adapter)


def test_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    adapter = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE)
    with pytest.raises(MissingApiKey, match="OPENAI_API_KEY"):
        adapter.chat_model("agent")


def test_chat_model_is_built_from_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    model = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE).chat_model("agent")
    assert isinstance(model, BaseChatModel)


def test_tool_call_round_trip_through_respx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    adapter = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE, http_client=httpx.Client())
    model = adapter.chat_model("agent").bind_tools(
        [
            {
                "type": "function",
                "function": {
                    "name": "find_available_slots",
                    "description": "Find slots",
                    "parameters": {
                        "type": "object",
                        "properties": {"service_code": {"type": "string"}},
                        "required": ["service_code"],
                    },
                },
            }
        ]
    )
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/chat/completions").mock(
            return_value=httpx.Response(200, json=_fixture("chat_tool_call.json"))
        )
        reply = model.invoke([HumanMessage(content="Busque una limpieza")])
    assert route.called
    assert reply.tool_calls
    assert reply.tool_calls[0]["name"] == "find_available_slots"
    assert reply.tool_calls[0]["args"] == {"service_code": "LIM", "limit": 3}


def test_text_round_trip_through_respx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    adapter = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE, http_client=httpx.Client())
    with respx.mock(assert_all_called=True) as router:
        router.post(f"{BASE}/chat/completions").mock(
            return_value=httpx.Response(200, json=_fixture("chat_text.json"))
        )
        reply = adapter.chat_model("agent").invoke([HumanMessage(content="horarios")])
    assert "08:00" in str(reply.content)


@pytest.mark.asyncio
async def test_health_reports_key_presence_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    health = await OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE).health()
    assert health.ok is True
    assert health.model_present is True
    assert health.detail is not None
    assert "key" in health.detail.lower()

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    missing = await OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE).health()
    assert missing.ok is False
    assert missing.detail is not None
    assert "OPENAI_API_KEY" in missing.detail


def test_summary_model_is_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    model = OpenAIChatModelAdapter(model="gpt-6-luna", base_url=BASE).chat_model("summary")
    assert isinstance(model, BaseChatModel)
