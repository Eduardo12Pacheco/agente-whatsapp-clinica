"""ChatModelPort contract: Fake and Ollama adapters (T6 acceptance)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from langchain_core.language_models import BaseChatModel

from clinic_whatsapp_agent.adapters.llm.fake import FakeChatModelAdapter, ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.ollama import OllamaChatModelAdapter
from clinic_whatsapp_agent.adapters.llm.scripts import load_script_text
from clinic_whatsapp_agent.application.ports import ChatModelPort, ModelInfo

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ollama"
BASE = "http://127.0.0.1:11500"


def _fake() -> FakeChatModelAdapter:
    script = load_script_text("script_id: demo\nentries:\n  - say: hola\n")
    runtime = ScriptRuntime(scripts={"demo": script}, default_script="demo", strict=False)
    return FakeChatModelAdapter(runtime)


def _ollama() -> OllamaChatModelAdapter:
    return OllamaChatModelAdapter(model="qwen2.5:7b-instruct", base_url=BASE)


def test_fake_satisfies_the_protocol() -> None:
    adapter = _fake()
    assert isinstance(adapter, ChatModelPort)
    assert isinstance(adapter.chat_model("agent"), BaseChatModel)
    info = adapter.describe()
    assert isinstance(info, ModelInfo)
    assert info.provider == "fake"


@pytest.mark.asyncio
async def test_fake_health_never_raises() -> None:
    health = await _fake().health()
    assert health.ok is True


@pytest.mark.asyncio
async def test_ollama_health_contract_uses_mocked_http() -> None:
    version = json.loads((FIXTURES / "version.json").read_text(encoding="utf-8"))
    tags = json.loads((FIXTURES / "tags.json").read_text(encoding="utf-8"))
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{BASE}/api/version").mock(return_value=httpx.Response(200, json=version))
        router.get(f"{BASE}/api/tags").mock(return_value=httpx.Response(200, json=tags))
        health = await _ollama().health()
    assert health.ok is True
    assert health.model_present is True


@pytest.mark.asyncio
async def test_ollama_health_never_raises_on_failure() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get(f"{BASE}/api/version").mock(side_effect=httpx.ConnectError("down"))
        health = await _ollama().health()
    assert health.ok is False


def test_ollama_satisfies_the_protocol() -> None:
    adapter = _ollama()
    assert isinstance(adapter, ChatModelPort)
    assert isinstance(adapter.chat_model("agent"), BaseChatModel)
    info = adapter.describe()
    assert isinstance(info, ModelInfo)
    assert info.provider == "ollama"
    assert info.model == "qwen2.5:7b-instruct"
