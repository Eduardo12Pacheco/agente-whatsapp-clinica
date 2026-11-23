"""Hybrid retrieval, confidence calibration and fallback equivalence (D8/D9)."""

from __future__ import annotations

import sqlite3
import statistics
import time
from pathlib import Path

import pytest
import yaml

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.knowledge import sqlite_index
from clinic_whatsapp_agent.adapters.knowledge.ingest import bundled_sources, ingest
from clinic_whatsapp_agent.adapters.knowledge.retriever import SqliteHybridRetriever
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.application.ports import EmbeddingError
from clinic_whatsapp_agent.config import Settings

_FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "rag"


def _load(name: str) -> list[dict[str, object]]:
    return yaml.safe_load((_FIXTURES / name).read_text(encoding="utf-8"))


async def _build(
    tmp_path: Path,
    *,
    embedder: FakeEmbedder | None = None,
    scope: str = "public",
) -> SqliteHybridRetriever:
    adapter = embedder or FakeEmbedder()
    path = tmp_path / f"{scope}.sqlite"
    await ingest(scope, bundled_sources(scope), adapter, path)  # type: ignore[arg-type]
    return SqliteHybridRetriever(SqliteKnowledgeIndex(path), adapter, scope=scope, k_final=5)


async def test_search_returns_ranked_chunks_and_confidence(tmp_path: Path) -> None:
    retriever = await _build(tmp_path)
    try:
        result = await retriever.search("¿cuánto cuesta una limpieza dental?", k=3)
        assert result.mode == "hybrid"
        assert 0.0 <= result.confidence <= 1.0
        assert result.chunks
        assert len(result.chunks) <= 3
        assert {chunk.doc_id for chunk in result.chunks} & {
            "preguntas-frecuentes",
            "servicios-y-precios",
        }
        scores = [chunk.score for chunk in result.chunks]
        assert scores == sorted(scores, reverse=True)
    finally:
        retriever.close()


async def test_faq_queries_hit_an_expected_document_in_the_top_three(
    tmp_path: Path,
) -> None:
    retriever = await _build(tmp_path)
    failures: list[str] = []
    try:
        for case in _load("faq_queries.yaml"):
            query = str(case["query"])
            expected = {str(doc) for doc in case["expect_doc_ids"]}  # type: ignore[union-attr]
            result = await retriever.search(query, k=3)
            found = {chunk.doc_id for chunk in result.chunks}
            if not found & expected:
                failures.append(f"{query} -> {sorted(found)}")
    finally:
        retriever.close()
    success_rate = 1.0 - len(failures) / len(_load("faq_queries.yaml"))
    assert success_rate >= 0.9, failures


async def test_out_of_domain_queries_stay_below_the_confidence_floor(
    tmp_path: Path,
) -> None:
    retriever = await _build(tmp_path)
    threshold = Settings().rag_min_confidence
    failures: list[tuple[str, float]] = []
    try:
        for case in _load("out_of_domain.yaml"):
            query = str(case["query"])
            result = await retriever.search(query, k=3)
            if result.confidence >= threshold:
                failures.append((query, result.confidence))
    finally:
        retriever.close()
    assert not failures, failures


async def test_fallback_mode_matches_the_sqlite_vec_ranking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    normal = await _build(tmp_path)
    queries = [str(case["query"]) for case in _load("faq_queries.yaml")][:20]
    try:
        expected = [(await normal.search(query, k=1)).chunks[0].id for query in queries]
    finally:
        normal.close()

    monkeypatch.setattr(sqlite_index.sqlite3, "connect", _connect_without_extension)
    fallback = await _build(tmp_path)
    try:
        assert (await fallback.stats())["mode"] == "vector-fallback"
        for query, expected_id in zip(queries, expected, strict=True):
            result = await fallback.search(query, k=1)
            assert result.mode == "vector-fallback"
            assert result.chunks[0].id == expected_id
    finally:
        fallback.close()


async def test_embedding_failure_degrades_to_fts(tmp_path: Path) -> None:
    retriever = await _build(tmp_path)
    try:
        retriever._embedder = FailingEmbedder()  # type: ignore[assignment]
        result = await retriever.search("horario de atención sábados", k=3)
        assert result.mode == "fts"
        assert result.confidence == 0.0
        assert result.chunks
    finally:
        retriever.close()


async def test_search_latency_stays_within_budget(tmp_path: Path) -> None:
    retriever = await _build(tmp_path)
    queries = [
        "¿a qué hora abren los sábados?",
        "¿cuánto cuesta una limpieza?",
        "¿aceptan seguros?",
        "¿cómo llego a Samborondón?",
        "¿qué hago en una emergencia?",
    ]
    durations: list[float] = []
    try:
        for index in range(100):
            started = time.perf_counter()
            await retriever.search(queries[index % len(queries)], k=5)
            durations.append((time.perf_counter() - started) * 1000.0)
    finally:
        retriever.close()
    p95 = statistics.quantiles(durations, n=20)[18]
    assert p95 < 300.0, p95


class FailingEmbedder:
    """Embedder that always reports a provider failure."""

    @property
    def embedder_id(self) -> str:
        return "failing"

    @property
    def dimension(self) -> int:
        return 256

    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingError("provider down")


class _NoExtensionConnection(sqlite3.Connection):
    """Connection whose extension loader always fails (simulated fallback)."""

    def enable_load_extension(self, enabled: bool) -> None:
        raise sqlite3.OperationalError("extension loading disabled")


def _connect_without_extension(
    database: str, *args: object, **kwargs: object
) -> sqlite3.Connection:
    kwargs.pop("factory", None)
    return _NoExtensionConnection(database, *args, **kwargs)  # type: ignore[arg-type]
