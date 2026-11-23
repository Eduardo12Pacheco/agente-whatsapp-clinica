"""Idempotent ingestion, classification isolation and rebuilds (D9/S32)."""

from __future__ import annotations

from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.knowledge.chunking import (
    ClassificationError,
    ParsedDocument,
    parse_markdown_document,
)
from clinic_whatsapp_agent.adapters.knowledge.ingest import ingest
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex

_PUBLIC = (
    "---\nid: precios\ntitle: Precios\nversion: '1.0'\n"
    "updated: 2026-11-22\nclassification: public\n---\n"
    "# Precios\n\n## Limpieza\n\nLa limpieza dental cuesta 40.00 dólares.\n"
)
_INTERNAL = (
    "---\nid: protocolo\ntitle: Protocolo\nversion: '1.0'\n"
    "updated: 2026-11-22\nclassification: internal\n---\n"
    "# Protocolo\n\n## Escalamiento\n\nLlame al +593 99 000 0777.\n"
)


class CountingEmbedder:
    """Wrap an embedder and count ``embed`` invocations (not texts)."""

    def __init__(self, *, embedder_id: str | None = None) -> None:
        self.inner = FakeEmbedder()
        self.calls = 0
        self._embedder_id = embedder_id or self.inner.embedder_id

    @property
    def embedder_id(self) -> str:
        return self._embedder_id

    @property
    def dimension(self) -> int:
        return self.inner.dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return await self.inner.embed(texts)


def _docs() -> list[ParsedDocument]:
    return [
        parse_markdown_document(_PUBLIC, path="kb/precios.md"),
        parse_markdown_document(_INTERNAL, path="kb-internal/protocolo.md"),
    ]


async def test_public_ingest_indexes_only_public_documents(tmp_path: Path) -> None:
    report = await ingest("public", _docs()[:1], CountingEmbedder(), tmp_path / "public.sqlite")
    assert report.scope == "public"
    assert report.documents == 1
    assert report.chunks == 1
    assert report.embedded_documents == 1
    assert report.embed_calls == 1
    assert report.rebuilt is True

    index = SqliteKnowledgeIndex(tmp_path / "public.sqlite")
    index.open()
    try:
        assert index.document_ids() == {"precios"}
        assert index.meta()["embedder_id"] == FakeEmbedder().embedder_id
    finally:
        index.close()


async def test_public_scope_rejects_internal_documents(tmp_path: Path) -> None:
    path = tmp_path / "public.sqlite"
    with pytest.raises(ClassificationError):
        await ingest("public", _docs(), CountingEmbedder(), path)
    assert not path.exists()


async def test_operator_scope_indexes_public_and_internal(tmp_path: Path) -> None:
    report = await ingest("operator", _docs(), CountingEmbedder(), tmp_path / "operator.sqlite")
    assert report.documents == 2
    assert report.chunks == 2
    index = SqliteKnowledgeIndex(tmp_path / "operator.sqlite")
    index.open()
    try:
        assert index.document_ids() == {"precios", "protocolo"}
    finally:
        index.close()


async def test_second_ingest_is_idempotent_and_leaves_built_at(tmp_path: Path) -> None:
    path = tmp_path / "public.sqlite"
    embedder = CountingEmbedder()
    await ingest("public", _docs()[:1], embedder, path)
    built_at = _meta(path).get("built_at")
    embedder.calls = 0

    report = await ingest("public", _docs()[:1], embedder, path)
    assert report.skipped_documents == 1
    assert report.embedded_documents == 0
    assert report.embed_calls == 0
    assert report.rebuilt is False
    assert embedder.calls == 0
    assert _meta(path).get("built_at") == built_at


async def test_changing_embedder_id_triggers_a_full_rebuild(tmp_path: Path) -> None:
    path = tmp_path / "public.sqlite"
    await ingest("public", _docs()[:1], CountingEmbedder(), path)
    other = CountingEmbedder(embedder_id="fake-hash-256-v2")

    report = await ingest("public", _docs()[:1], other, path)
    assert report.rebuilt is True
    assert report.embedded_documents == 1
    assert report.embed_calls == 1
    assert other.calls == 1
    assert _meta(path)["embedder_id"] == "fake-hash-256-v2"


async def test_removed_documents_disappear_from_the_index(tmp_path: Path) -> None:
    path = tmp_path / "public.sqlite"
    await ingest("public", _docs()[:1], CountingEmbedder(), path)
    assert _meta(path)["embedder_id"]
    report = await ingest("public", [], CountingEmbedder(), path)
    assert report.documents == 0
    assert report.chunks == 0


def _meta(path: Path) -> dict[str, str]:
    index = SqliteKnowledgeIndex(path)
    index.open()
    try:
        return index.meta()
    finally:
        index.close()
