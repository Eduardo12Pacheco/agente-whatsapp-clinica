"""Select the configured chat-model adapter (D5)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from clinic_whatsapp_agent.adapters.llm.fake import FakeChatModelAdapter, ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.ollama import OllamaChatModelAdapter
from clinic_whatsapp_agent.adapters.llm.openai import OpenAIChatModelAdapter
from clinic_whatsapp_agent.adapters.llm.scripts import (
    Script,
    ScriptContext,
    load_script_file,
)
from clinic_whatsapp_agent.application.ports import ChatModelPort, SecretStorePort
from clinic_whatsapp_agent.config import Settings

__all__ = ["build_chat_model"]


def _build_fake_runtime(  # noqa: PLR0913 - explicit fake-model wiring
    *,
    fake_runtime: ScriptRuntime | None,
    fake_scripts: Mapping[str, Script] | None,
    fake_script_paths: Sequence[str | Path] | None,
    fake_default_script: str | None,
    fake_strict: bool,
    script_context: ScriptContext | None,
) -> ScriptRuntime:
    if fake_runtime is not None:
        return fake_runtime
    scripts: dict[str, Script] = dict(fake_scripts or {})
    for path in fake_script_paths or ():
        script = load_script_file(path, context=script_context)
        scripts[script.script_id] = script
    if not scripts:
        raise ValueError(
            "the fake provider requires at least one fake script "
            "(fake_runtime, fake_scripts or fake_script_paths)"
        )
    default = fake_default_script
    if default is None and len(scripts) == 1:
        default = next(iter(scripts))
    return ScriptRuntime(
        scripts=scripts,
        default_script=default,
        strict=fake_strict,
        context=script_context,
    )


def build_chat_model(  # noqa: PLR0913 - explicit adapter selection
    settings: Settings,
    *,
    secret_store: SecretStorePort | None = None,
    fake_runtime: ScriptRuntime | None = None,
    fake_scripts: Mapping[str, Script] | None = None,
    fake_script_paths: Sequence[str | Path] | None = None,
    fake_default_script: str | None = None,
    fake_strict: bool = True,
    script_context: ScriptContext | None = None,
) -> ChatModelPort:
    """Return the adapter selected by ``settings.model_provider``."""
    provider = settings.model_provider
    if provider == "fake":
        runtime = _build_fake_runtime(
            fake_runtime=fake_runtime,
            fake_scripts=fake_scripts,
            fake_script_paths=fake_script_paths,
            fake_default_script=fake_default_script,
            fake_strict=fake_strict,
            script_context=script_context,
        )
        return FakeChatModelAdapter(runtime)
    if provider == "openai":
        return OpenAIChatModelAdapter(
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            secret_store=secret_store,
        )
    return OllamaChatModelAdapter(model=settings.chat_model, base_url=settings.ollama_url)
