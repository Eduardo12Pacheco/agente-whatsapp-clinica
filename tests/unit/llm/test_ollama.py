"""Ollama chat adapter: health, model presence and invocation via respx (D5)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from clinic_whatsapp_agent.adapters.llm.ollama import (
    DEFAULT_MODEL,
    PULL_COMMAND,
    UP_COMMAND,
    OllamaChatModelAdapter,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "ollama"
BASE = "http://127.0.0.1:11500"


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _adapter() -> OllamaChatModelAdapter:
    return OllamaChatModelAdapter(model=DEFAULT_MODEL, base_url=BASE)


def test_describe_reports_provider_and_model() -> None:
    info = _adapter().describe()
    assert info.provider == "ollama"
    assert info.model == DEFAULT_MODEL
    assert info.base_url == BASE
    assert info.purpose == "agent"


@pytest.mark.asyncio
async def test_health_ok_reports_model_present() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{BASE}/api/version").mock(
            return_value=httpx.Response(200, json=_fixture("version.json"))
        )
        router.get(f"{BASE}/api/tags").mock(
            return_value=httpx.Response(200, json=_fixture("tags.json"))
        )
        health = await _adapter().health()
    assert health.ok is True
    assert health.reachable is True
    assert health.model_present is True
    assert health.provider == "ollama"
    assert health.latency_ms is not None
    assert health.detail is not None
    assert "0.40.17" in health.detail


@pytest.mark.asyncio
async def test_health_reports_missing_model_with_pull_command() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{BASE}/api/version").mock(
            return_value=httpx.Response(200, json=_fixture("version.json"))
        )
        router.get(f"{BASE}/api/tags").mock(return_value=httpx.Response(200, json={"models": []}))
        health = await _adapter().health()
    assert health.ok is False
    assert health.reachable is True
    assert health.model_present is False
    assert health.detail is not None
    assert PULL_COMMAND in health.detail


@pytest.mark.asyncio
async def test_health_never_raises_on_connection_error() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{BASE}/api/version").mock(side_effect=httpx.ConnectError("refused"))
        health = await _adapter().health()
    assert health.ok is False
    assert health.reachable is False
    assert health.detail is not None
    assert UP_COMMAND in health.detail


def test_chat_model_builds_chat_ollama() -> None:
    model = _adapter().chat_model("agent")
    assert isinstance(model, BaseChatModel)
    assert model.model == DEFAULT_MODEL  # type: ignore[attr-defined]


def test_invoke_round_trip_through_respx() -> None:
    payload = {
        "model": DEFAULT_MODEL,
        "created_at": "2026-12-01T00:00:00Z",
        "message": {"role": "assistant", "content": "Hola, ¿en qué le ayudo?"},
        "done": True,
        "done_reason": "stop",
        "total_duration": 1,
        "load_duration": 1,
        "prompt_eval_count": 4,
        "prompt_eval_duration": 1,
        "eval_count": 7,
        "eval_duration": 1,
    }
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/api/chat").mock(return_value=httpx.Response(200, json=payload))
        reply = _adapter().chat_model("agent").invoke([HumanMessage(content="Hola")])
    assert route.called
    assert reply.content == "Hola, ¿en qué le ayudo?"
    assert reply.usage_metadata is not None
    assert reply.usage_metadata["input_tokens"] == 4
