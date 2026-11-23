"""SQLite knowledge index: FTS5, sqlite-vec and pure-Python fallback (D8)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.knowledge import sqlite_index
from clinic_whatsapp_agent.adapters.knowledge.chunking import (
    ParsedDocument,
    parse_markdown_document,
)
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex

_DOC_A = (
    "---\nid: precios\ntitle: Precios\nversion: '1.0'\n"
    "updated: 2026-11-22\nclassification: public\n---\n"
    "# Precios\n\n## Limpieza\n\nLa limpieza dental cuesta 40.00 dólares.\n"
)
_DOC_B = (
    "---\nid: horarios\ntitle: Horarios\nversion: '1.0'\n"
    "updated: 2026-11-22\nclassification: public\n---\n"
    "# Horarios\n\n## Sábados\n\nLos sábados atendemos de 08:00 a 13:00.\n"
)


def _documents() -> list[ParsedDocument]:
    return [
        parse_markdown_document(_DOC_A, path="kb/precios.md"),
        parse_markdown_document(_DOC_B, path="kb/horarios.md"),
    ]


def _build(
    path: Path, *, embedder: FakeEmbedder | None = None
) -> tuple[SqliteKnowledgeIndex, FakeEmbedder]:
    embedder = embedder or FakeEmbedder()
    index = SqliteKnowledgeIndex(path)
    index.open()
    index.reset(embedder_id=embedder.embedder_id, dimension=embedder.dimension)
    for document in _documents():
        vectors = [embedder.embed_sync(chunk.text) for chunk in document.chunks]
        index.upsert_document(document, vectors)
    return index, embedder


def test_fts_returns_the_expected_document(tmp_path: Path) -> None:
    index, _ = _build(tmp_path / "knowledge.sqlite")
    try:
        hits = index.fts("¿cuánto cuesta una limpieza?", 5)
        assert hits
        assert any("Limpieza" in index.chunk(hit).heading for hit in hits if index.chunk(hit))
        assert "precios" in {index.chunk(hit).doc_id for hit in hits if index.chunk(hit)}
    finally:
        index.close()


def test_knn_returns_the_closest_chunk(tmp_path: Path) -> None:
    index, embedder = _build(tmp_path / "knowledge.sqlite")
    try:
        query = embedder.embed_sync("precio limpieza dental 40.00")
        hits = index.knn(query, 3)
        assert hits
        chunk_id, similarity = hits[0]
        assert similarity > 0.5
        record = index.chunk(chunk_id)
        assert record is not None
        assert "Limpieza" in record.heading
    finally:
        index.close()


def test_reopening_the_index_preserves_documents_and_counts(tmp_path: Path) -> None:
    path = tmp_path / "knowledge.sqlite"
    index, _ = _build(path)
    assert index.document_count() == 2
    chunks = index.chunk_count()
    index.close()

    reopened = SqliteKnowledgeIndex(path)
    reopened.open()
    try:
        assert reopened.document_count() == 2
        assert reopened.chunk_count() == chunks
        assert reopened.vec_ok is True
        assert reopened.meta()["dimension"] == "256"
    finally:
        reopened.close()


def test_delete_document_removes_its_chunks_and_meta(tmp_path: Path) -> None:
    index, _ = _build(tmp_path / "knowledge.sqlite")
    try:
        index.delete_document("precios")
        assert index.document_count() == 1
        assert index.document_sha256("precios") is None
        assert not index.fts("limpieza dental", 5)
    finally:
        index.close()


def test_pure_python_fallback_matches_sqlite_vec_ranking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    normal, embedder = _build(tmp_path / "normal.sqlite")
    try:
        queries = [
            "precio limpieza",
            "horario sábados",
            "atención dental",
            "40.00 dólares",
            "sábados abren",
        ]
        expected = [normal.knn(embedder.embed_sync(text), 3)[0][0] for text in queries]
    finally:
        normal.close()

    monkeypatch.setattr(sqlite_index.sqlite3, "connect", _connect_without_extension)
    fallback, _ = _build(tmp_path / "fallback.sqlite", embedder=embedder)
    try:
        assert fallback.vec_ok is False
        for text, expected_id in zip(queries, expected, strict=True):
            actual = fallback.knn(embedder.embed_sync(text), 3)[0][0]
            assert actual == expected_id
    finally:
        fallback.close()


class _NoExtensionConnection(sqlite3.Connection):
    """Connection whose extension loader always fails (simulated fallback)."""

    def enable_load_extension(self, enabled: bool) -> None:
        raise sqlite3.OperationalError("extension loading disabled")


def _connect_without_extension(
    database: str, *args: object, **kwargs: object
) -> sqlite3.Connection:
    kwargs.pop("factory", None)
    return _NoExtensionConnection(database, *args, **kwargs)  # type: ignore[arg-type]
