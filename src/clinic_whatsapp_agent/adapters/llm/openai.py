"""Optional OpenAI chat adapter (D5).

``langchain_openai`` is imported only when the provider is selected, so the
default Ollama/fake installation has no OpenAI dependency. The API key comes from
``OPENAI_API_KEY`` first and from the 0600 :class:`FileSecretStore` second; it is
never logged, echoed or included in ``repr``.
"""

from __future__ import annotations

import os
from typing import Any, cast

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult
from pydantic import SecretStr

from clinic_whatsapp_agent.application.ports import ModelHealth, ModelInfo

__all__ = [
    "MissingApiKey",
    "OpenAIChatModelAdapter",
    "OptionalDependencyMissing",
]

_INSTALL_HINT = "pip install 'clinic-whatsapp-agent[openai]'"


class OptionalDependencyMissing(RuntimeError):
    """The ``[openai]`` extra is not installed."""


class MissingApiKey(RuntimeError):
    """No OpenAI API key is configured in the environment or secret store."""


def _import_chat_openai() -> Any:
    try:
        from langchain_openai import ChatOpenAI  # noqa: PLC0415 - optional dependency
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise OptionalDependencyMissing(
            f"langchain-openai is not installed; run: {_INSTALL_HINT}"
        ) from exc

    class _ConversationSafeOpenAI(ChatOpenAI):
        """Ignore the agent's internal ``conversation_id`` binding (fake-only)."""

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

    return _ConversationSafeOpenAI


class OpenAIChatModelAdapter:
    """``ChatModelPort`` adapter for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        *,
        model: str = "gpt-6-luna",
        base_url: str = "https://api.openai.com/v1",
        secret_store: object | None = None,
        temperature: float = 0.2,
        http_client: object | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._secret_store = secret_store
        self._temperature = temperature
        self._http_client = http_client
        self._models: dict[str, BaseChatModel] = {}

    def __repr__(self) -> str:
        return f"OpenAIChatModelAdapter(model={self._model!r}, base_url={self._base_url!r})"

    def _resolve_api_key(self) -> str | None:
        from_env = os.environ.get("OPENAI_API_KEY")
        if from_env:
            return from_env
        getter = getattr(self._secret_store, "get", None)
        if callable(getter):
            value = getter("openai_api_key")
            if isinstance(value, str) and value:
                return value
        return None

    def chat_model(self, purpose: str = "agent") -> BaseChatModel:
        """Build (and cache) the OpenAI chat model for a purpose."""
        if purpose in self._models:
            return self._models[purpose]
        api_key = self._resolve_api_key()
        if api_key is None:
            raise MissingApiKey(
                "Set OPENAI_API_KEY (or store it in Ajustes) to use the OpenAI provider"
            )
        chat_openai = _import_chat_openai()
        extra: dict[str, object] = {}
        if self._http_client is not None:
            extra["http_client"] = self._http_client
        model = cast(
            "BaseChatModel",
            chat_openai(
                model=self._model,
                api_key=SecretStr(api_key),
                base_url=self._base_url,
                temperature=self._temperature,
                max_retries=2,
                timeout=60,
                seed=42,
                # Keep the Chat Completions API: deterministic `seed` and tool calls
                # are supported there for every catalogue model (the Responses API
                # rejects `seed`).
                use_responses_api=False,
                **extra,
            ),
        )
        self._models[purpose] = model
        return model

    def describe(self) -> ModelInfo:
        """Describe the configured provider/model pair (never includes the key)."""
        return ModelInfo(
            provider="openai", model=self._model, purpose="agent", base_url=self._base_url
        )

    async def health(self) -> ModelHealth:
        """Report key presence without making a paid network call."""
        configured = self._resolve_api_key() is not None
        if configured:
            return ModelHealth(
                ok=True,
                provider="openai",
                model=self._model,
                reachable=True,
                model_present=True,
                detail="OpenAI API key configured; calls are not probed to avoid cost",
                latency_ms=0.0,
            )
        return ModelHealth(
            ok=False,
            provider="openai",
            model=self._model,
            reachable=False,
            model_present=False,
            detail="OPENAI_API_KEY is not configured in the environment or secret store",
            latency_ms=0.0,
        )
