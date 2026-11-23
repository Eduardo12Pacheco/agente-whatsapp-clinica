"""Provider factories and bootstrap wiring (D5/D6/T6)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_whatsapp_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_whatsapp_agent.adapters.llm.factory import build_chat_model
from clinic_whatsapp_agent.adapters.llm.fake import FakeChatModelAdapter, ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.ollama import OllamaChatModelAdapter
from clinic_whatsapp_agent.adapters.llm.openai import OpenAIChatModelAdapter
from clinic_whatsapp_agent.adapters.llm.scripts import load_script_text
from clinic_whatsapp_agent.application.ports import ChatModelPort, EmbeddingsPort
from clinic_whatsapp_agent.bootstrap import (
    build_chat_model as bootstrap_chat_model,
)
from clinic_whatsapp_agent.bootstrap import (
    build_clock,
    build_embedder,
    build_secret_store,
)
from clinic_whatsapp_agent.config import Settings


def _runtime() -> ScriptRuntime:
    script = load_script_text("script_id: demo\nentries:\n  - say: hola\n")
    return ScriptRuntime(scripts={"demo": script}, default_script="demo", strict=False)


def test_build_chat_model_selects_fake(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, model_provider="fake")
    adapter = build_chat_model(settings, fake_runtime=_runtime())
    assert isinstance(adapter, FakeChatModelAdapter)
    assert isinstance(adapter, ChatModelPort)


def test_build_chat_model_selects_ollama(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path)
    adapter = build_chat_model(settings)
    assert isinstance(adapter, OllamaChatModelAdapter)


def test_build_chat_model_selects_openai(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, model_provider="openai")
    adapter = build_chat_model(settings)
    assert isinstance(adapter, OpenAIChatModelAdapter)


def test_build_embedder_selects_each_provider(tmp_path: Path) -> None:
    fake = build_embedder(Settings(home=tmp_path, embed_provider="fake"))
    assert isinstance(fake, FakeEmbedder)
    assert isinstance(fake, EmbeddingsPort)
    ollama = build_embedder(Settings(home=tmp_path))
    assert isinstance(ollama, OllamaEmbedder)
    openai = build_embedder(Settings(home=tmp_path, embed_provider="openai"), api_key="sk-test")
    assert isinstance(openai, OpenAIEmbedder)


def test_bootstrap_builds_clock_and_secret_store(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, clock="frozen")
    clock = build_clock(settings, frozen_at=datetime(2026, 12, 1, 9, 0))
    assert clock.local_now().hour == 9
    store = build_secret_store(settings)
    store.set("openai_api_key", "sk-test")
    assert store.get("openai_api_key") == "sk-test"
    assert settings.secrets_path.exists()


def test_bootstrap_chat_model_delegates(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, model_provider="fake")
    assert isinstance(bootstrap_chat_model(settings, fake_runtime=_runtime()), FakeChatModelAdapter)


def test_factory_builds_a_runtime_from_scripts(tmp_path: Path) -> None:
    path = tmp_path / "demo.yaml"
    path.write_text("script_id: from_file\nentries:\n  - say: hola\n", encoding="utf-8")
    adapter = build_chat_model(
        Settings(home=tmp_path, model_provider="fake"),
        fake_script_paths=[path],
        fake_default_script="from_file",
        fake_strict=False,
    )
    assert isinstance(adapter, FakeChatModelAdapter)
    assert adapter.describe().model == "from_file"


def test_fake_provider_without_scripts_fails_clearly(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fake script"):
        build_chat_model(Settings(home=tmp_path, model_provider="fake"))
