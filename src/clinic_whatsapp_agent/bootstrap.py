"""Composition root: build the configured ports from :class:`Settings`.

T6 wires the clock, secret store, chat model and embeddings; later tasks extend
this module with repositories, the graph and the application services.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from clinic_whatsapp_agent.adapters.clock import DemoClock, FrozenClock, SystemClock
from clinic_whatsapp_agent.adapters.embeddings.factory import (
    build_embedder as _build_embedder,
)
from clinic_whatsapp_agent.adapters.knowledge.retriever import SqliteHybridRetriever
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.adapters.llm.factory import build_chat_model as _build_chat_model
from clinic_whatsapp_agent.adapters.llm.fake import ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.scripts import Script, ScriptContext
from clinic_whatsapp_agent.adapters.secrets import FileSecretStore
from clinic_whatsapp_agent.application.graph.builder import (
    build_graph,
    internal_document_shingles,
    invoke_graph,
)
from clinic_whatsapp_agent.application.ports import (
    ChatModelPort,
    Clock,
    EmbeddingsPort,
    SecretStorePort,
)
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.config import ClockMode, ModelProvider, Settings

__all__ = [
    "build_chat_model",
    "build_clock",
    "build_embedder",
    "build_graph",
    "build_knowledge_service",
    "build_secret_store",
    "internal_document_shingles",
    "invoke_graph",
    "open_checkpointer",
]


def build_secret_store(settings: Settings) -> FileSecretStore:
    """Open (and create on first write) the 0600 JSON secret store."""
    return FileSecretStore(settings.secrets_path)


def build_clock(
    settings: Settings,
    *,
    mode: ClockMode | None = None,
    frozen_at: datetime | None = None,
) -> Clock:
    """Build the clock selected by ``mode`` (or ``settings.clock``)."""
    selected = mode or settings.clock
    if selected == "demo":
        return DemoClock()
    if selected == "frozen":
        if frozen_at is None:
            raise ValueError("the frozen clock requires frozen_at")
        return FrozenClock(frozen_at)
    return SystemClock()


def build_chat_model(  # noqa: PLR0913 - mirrors the factory options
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
    """Build the configured chat-model adapter, creating the secret store if needed."""
    store = secret_store
    if store is None and settings.model_provider == "openai":
        store = build_secret_store(settings)
    return _build_chat_model(
        settings,
        secret_store=store,
        fake_runtime=fake_runtime,
        fake_scripts=fake_scripts,
        fake_script_paths=fake_script_paths,
        fake_default_script=fake_default_script,
        fake_strict=fake_strict,
        script_context=script_context,
    )


def build_embedder(
    settings: Settings,
    *,
    secret_store: SecretStorePort | None = None,
    api_key: str | None = None,
) -> EmbeddingsPort:
    """Build the configured embeddings adapter, creating the secret store if needed."""
    store = secret_store
    if store is None and settings.embed_provider == "openai":
        store = build_secret_store(settings)
    return _build_embedder(settings, secret_store=store, api_key=api_key)


def build_knowledge_service(
    settings: Settings,
    *,
    embedder: EmbeddingsPort | None = None,
    embed_provider: ModelProvider | None = None,
) -> KnowledgeService:
    """Wire both isolated hybrid retrievers around the configured embedder."""
    adapter = embedder
    if adapter is None:
        effective = settings
        if embed_provider is not None:
            effective = settings.model_copy(update={"embed_provider": embed_provider})
        adapter = build_embedder(effective)
    public = SqliteHybridRetriever(
        SqliteKnowledgeIndex(settings.knowledge_public_path),
        adapter,
        scope="public",
        k_final=settings.rag_top_k,
    )
    operator = SqliteHybridRetriever(
        SqliteKnowledgeIndex(settings.knowledge_operator_path),
        adapter,
        scope="operator",
        k_final=settings.rag_top_k,
    )
    return KnowledgeService(
        public,
        operator,
        min_confidence=settings.rag_min_confidence,
    )


@asynccontextmanager
async def open_checkpointer(path: str | Path) -> AsyncIterator[AsyncSqliteSaver]:
    """Open the async SQLite checkpointer on a WAL connection (D4)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = await aiosqlite.connect(target)
    try:
        await connection.execute("PRAGMA journal_mode=WAL")
        await connection.execute("PRAGMA busy_timeout=5000")
        saver = AsyncSqliteSaver(connection)
        await saver.setup()
        yield saver
    finally:
        await connection.close()
