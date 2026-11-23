"""Select the configured embeddings adapter (D6)."""

from __future__ import annotations

import os

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_whatsapp_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_whatsapp_agent.adapters.llm.openai import MissingApiKey
from clinic_whatsapp_agent.application.ports import EmbeddingsPort, SecretStorePort
from clinic_whatsapp_agent.config import Settings

__all__ = ["build_embedder"]


def _openai_key(secret_store: SecretStorePort | None, explicit: str | None) -> str | None:
    if explicit:
        return explicit
    from_env = os.environ.get("OPENAI_API_KEY")
    if from_env:
        return from_env
    getter = getattr(secret_store, "get", None)
    if callable(getter):
        value = getter("openai_api_key")
        if isinstance(value, str) and value:
            return value
    return None


def build_embedder(
    settings: Settings,
    *,
    secret_store: SecretStorePort | None = None,
    api_key: str | None = None,
) -> EmbeddingsPort:
    """Return the adapter selected by ``settings.embed_provider``."""
    provider = settings.embed_provider
    if provider == "fake":
        return FakeEmbedder()
    if provider == "openai":
        key = _openai_key(secret_store, api_key)
        if key is None:
            raise MissingApiKey(
                "Set OPENAI_API_KEY (or store it in Ajustes) to use the OpenAI embeddings provider"
            )
        return OpenAIEmbedder(
            model=settings.openai_embed_model,
            base_url=settings.openai_base_url,
            api_key=key,
        )
    return OllamaEmbedder(model=settings.embed_model, base_url=settings.ollama_url)
