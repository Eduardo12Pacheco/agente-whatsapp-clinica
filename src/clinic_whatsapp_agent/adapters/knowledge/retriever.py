"""Hybrid FTS5 + vector retrieval with Reciprocal Rank Fusion (D8/D9).

The retriever embeds the query once, asks the index for its FTS top-20 and its
vector top-20, fuses both ranked lists with ``RRF(k=60)`` and returns the top
``k`` chunks. ``confidence`` is the best cosine similarity among the vector
hits, which the application uses for the low-confidence escalation trigger.
"""

from __future__ import annotations

import asyncio

from clinic_whatsapp_agent.adapters.knowledge.ingest import bundled_sources, ingest
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import (
    SqliteKnowledgeIndex,
)
from clinic_whatsapp_agent.application.ports import (
    Chunk,
    EmbeddingError,
    EmbeddingsPort,
    IndexReport,
    RetrievalResult,
)

__all__ = ["RRF_K", "SqliteHybridRetriever"]

RRF_K = 60
_CANDIDATES = 20


class SqliteHybridRetriever:
    """Hybrid retriever bound to one knowledge scope and database file."""

    def __init__(
        self,
        index: SqliteKnowledgeIndex,
        embedder: EmbeddingsPort,
        *,
        scope: str,
        k_final: int = 5,
        rrf_k: int = RRF_K,
    ) -> None:
        if scope not in ("public", "operator"):
            raise ValueError(f"unknown knowledge scope: {scope}")
        self._index = index
        self._embedder = embedder
        self._scope = scope
        self._k_final = k_final
        self._rrf_k = rrf_k
        self._index.open()

    @property
    def scope(self) -> str:
        """The index scope this retriever is bound to."""
        return self._scope

    async def search(self, query: str, *, scope: str | None = None, k: int = 5) -> RetrievalResult:
        """Search the bound scope and fuse full-text and vector rankings."""
        if scope is not None and scope != self._scope:
            raise ValueError(f"retriever is bound to scope {self._scope!r}, not {scope!r}")
        limit = max(1, k or self._k_final)
        try:
            vectors = await self._embedder.embed([query])
        except EmbeddingError:
            vectors = []
        if not vectors:
            mode = "fts"
            vector_hits: list[tuple[int, float]] = []
        else:
            vector_hits = await asyncio.to_thread(self._index.knn, vectors[0], _CANDIDATES)
            mode = "hybrid" if self._index.vec_ok else "vector-fallback"
            if not vector_hits:
                mode = "fts"
        return await asyncio.to_thread(self._fuse, query, limit, vector_hits, mode)

    async def reindex(self) -> IndexReport:
        """Incrementally rebuild this scope from the packaged documents."""
        return await ingest(
            self._scope,
            bundled_sources(self._scope),  # type: ignore[arg-type]
            self._embedder,
            self._index.path,
        )

    async def stats(self) -> dict[str, object]:
        """Return index statistics plus the bound scope."""
        statistics = await asyncio.to_thread(self._index.stats)
        return {"scope": self._scope, **statistics}

    def close(self) -> None:
        """Close the underlying database connection."""
        self._index.close()

    def _fuse(
        self,
        query: str,
        limit: int,
        vector_hits: list[tuple[int, float]],
        mode: str,
    ) -> RetrievalResult:
        fts_ids = self._index.fts(query, _CANDIDATES)
        ranks: dict[int, float] = {}
        for ranked in (fts_ids, [chunk_id for chunk_id, _ in vector_hits]):
            for rank, chunk_id in enumerate(ranked, start=1):
                ranks[chunk_id] = ranks.get(chunk_id, 0.0) + 1.0 / (self._rrf_k + rank)
        ordered = sorted(ranks, key=lambda chunk_id: (-ranks[chunk_id], chunk_id))[:limit]
        records = self._index.chunks(ordered)
        confidence = max((similarity for _, similarity in vector_hits), default=0.0)
        confidence = min(1.0, max(0.0, confidence))
        if not records:
            mode = "fts"
        return RetrievalResult(
            chunks=tuple(
                Chunk(
                    id=record.id,
                    doc_id=record.doc_id,
                    title=record.title,
                    heading=record.heading,
                    text=record.text,
                    classification=record.classification,
                    score=ranks.get(record.id, 0.0),
                )
                for record in records
            ),
            confidence=confidence,
            mode=mode,  # type: ignore[arg-type]
        )
