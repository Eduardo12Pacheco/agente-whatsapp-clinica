"""Ollama chat adapter (D5): lazy ``ChatOllama`` plus a non-raising health check."""

from __future__ import annotations

import time
from typing import Any

import httpx
from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from langchain_ollama import ChatOllama

from clinic_whatsapp_agent.application.ports import ModelHealth, ModelInfo

__all__ = [
    "DEFAULT_MODEL",
    "PULL_COMMAND",
    "UP_COMMAND",
    "OllamaChatModelAdapter",
]

DEFAULT_MODEL = "qwen2.5:7b-instruct"
PULL_COMMAND = f"docker exec ollama-agentes ollama pull {DEFAULT_MODEL}"
UP_COMMAND = (
    "docker start ollama-agentes || docker run -d --gpus all -p 11500:11434 "
    "-v ollama-agentes:/root/.ollama --name ollama-agentes ollama/ollama"
)
_HEALTH_TIMEOUT_S = 2.0


def _base_url(value: str) -> str:
    return value.rstrip("/")


class _ConversationSafeOllama(ChatOllama):
    """``ChatOllama`` that ignores the agent's internal conversation binding.

    The graph binds ``conversation_id`` so the scripted fake can pick a script per
    conversation; a real provider must never receive that transport argument.
    """

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        kwargs.pop("conversation_id", None)
        return super()._generate(messages, stop, run_manager, **kwargs)

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        kwargs.pop("conversation_id", None)
        return await super()._agenerate(messages, stop, run_manager, **kwargs)


class OllamaChatModelAdapter:
    """``ChatModelPort`` adapter backed by a local Ollama server."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        base_url: str = "http://127.0.0.1:11434",
        temperature: float = 0.2,
        timeout_s: float = _HEALTH_TIMEOUT_S,
    ) -> None:
        self._model = model
        self._base_url = _base_url(base_url)
        self._temperature = temperature
        self._timeout_s = timeout_s
        self._models: dict[str, BaseChatModel] = {}

    def __repr__(self) -> str:
        return f"OllamaChatModelAdapter(model={self._model!r}, base_url={self._base_url!r})"

    def chat_model(self, purpose: str = "agent") -> BaseChatModel:
        """Build (and cache) the LangChain model for a purpose."""
        if purpose not in self._models:
            self._models[purpose] = _ConversationSafeOllama(
                model=self._model,
                base_url=self._base_url,
                temperature=self._temperature,
                num_ctx=8192,
                num_predict=512,
                seed=42,
                keep_alive="30m",
            )
        return self._models[purpose]

    def describe(self) -> ModelInfo:
        """Describe the configured provider/model pair."""
        return ModelInfo(
            provider="ollama", model=self._model, purpose="agent", base_url=self._base_url
        )

    async def health(self) -> ModelHealth:
        """Check ``/api/version`` and ``/api/tags`` without ever raising."""
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                version_response = await client.get(f"{self._base_url}/api/version")
                version_response.raise_for_status()
                version_payload: dict[str, Any] = version_response.json()
                tags_response = await client.get(f"{self._base_url}/api/tags")
                tags_response.raise_for_status()
                tags_payload: dict[str, Any] = tags_response.json()
        except Exception as exc:  # health must never raise to the caller
            return ModelHealth(
                ok=False,
                provider="ollama",
                model=self._model,
                reachable=False,
                model_present=False,
                detail=(
                    f"Ollama unreachable at {self._base_url}: {exc}. Start it with: {UP_COMMAND}"
                ),
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        version = str(version_payload.get("version", "unknown"))
        raw_models = tags_payload.get("models")
        names: set[str] = set()
        if isinstance(raw_models, list):
            for entry in raw_models:
                if isinstance(entry, dict):
                    for key in ("name", "model"):
                        value = entry.get(key)
                        if isinstance(value, str):
                            names.add(value)
        present = self._model in names or any(name == f"{self._model}:latest" for name in names)
        if present:
            return ModelHealth(
                ok=True,
                provider="ollama",
                model=self._model,
                reachable=True,
                model_present=True,
                detail=f"Ollama {version} reachable; model {self._model} present",
                latency_ms=latency_ms,
            )
        return ModelHealth(
            ok=False,
            provider="ollama",
            model=self._model,
            reachable=True,
            model_present=False,
            detail=(
                f"Ollama {version} reachable but model {self._model} is missing. "
                f"Pull it with: {PULL_COMMAND}"
            ),
            latency_ms=latency_ms,
        )
