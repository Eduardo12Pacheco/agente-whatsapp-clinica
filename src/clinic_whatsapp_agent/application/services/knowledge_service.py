"""Application service owning the two isolated knowledge retrievers (D9/S84).

The public index answers patient-facing questions and can never contain the
internal protocol; the operator index adds it for the console search. The service
is adapter-agnostic: it receives two :class:`KnowledgeRetrieverPort` instances
wired by ``bootstrap``.
"""

from __future__ import annotations

import asyncio

from clinic_whatsapp_agent.application.ports import (
    IndexReport,
    KnowledgeRetrieverPort,
    RetrievalResult,
)

__all__ = ["KnowledgeService"]


class KnowledgeService:
    """Route searches to the public or operator index and keep both fresh."""

    def __init__(
        self,
        public: KnowledgeRetrieverPort,
        operator: KnowledgeRetrieverPort,
        *,
        min_confidence: float = 0.30,
    ) -> None:
        self._public = public
        self._operator = operator
        self._min_confidence = min_confidence
        self._lock = asyncio.Lock()
        self._ensured = False
        self._cached_reports: tuple[IndexReport, IndexReport] | None = None

    @property
    def min_confidence(self) -> float:
        """Configured low-confidence threshold used by the escalation logic."""
        return self._min_confidence

    def is_confident(self, result: RetrievalResult) -> bool:
        """Whether a retrieval result clears the configured confidence floor."""
        return result.confidence >= self._min_confidence

    async def ensure_indexes(self) -> tuple[IndexReport, IndexReport]:
        """Build or refresh both indexes once per process (idempotent)."""
        async with self._lock:
            if self._ensured and self._cached_reports is not None:
                return self._cached_reports
            public_report = await self._public.reindex()
            operator_report = await self._operator.reindex()
            self._ensured = True
            self._cached_reports = (public_report, operator_report)
            return public_report, operator_report

    async def reindex(self) -> tuple[IndexReport, IndexReport]:
        """Force an ingestion pass over both scopes and return their reports."""
        async with self._lock:
            public_report = await self._public.reindex()
            operator_report = await self._operator.reindex()
            self._ensured = True
            self._cached_reports = (public_report, operator_report)
            return public_report, operator_report

    async def search_public(self, query: str, *, k: int = 5) -> RetrievalResult:
        """Search the patient-facing index (public documents only)."""
        await self.ensure_indexes()
        return await self._public.search(query, k=k)

    async def search_operator(self, query: str, *, k: int = 5) -> RetrievalResult:
        """Search the operator index (public plus internal documents)."""
        await self.ensure_indexes()
        return await self._operator.search(query, k=k)

    async def stats(self) -> dict[str, object]:
        """Return both index statistics for the API and ``doctor``."""
        return {
            "public": await self._public.stats(),
            "operator": await self._operator.stats(),
        }

    def close(self) -> None:
        """Release both database connections."""
        for retriever in (self._public, self._operator):
            close = getattr(retriever, "close", None)
            if callable(close):
                close()
