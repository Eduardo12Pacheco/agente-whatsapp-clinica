"""Idempotent knowledge ingestion into one isolated scope (D9/S32).

``public`` indexes carry only ``classification: public`` documents; ``operator``
indexes carry the public documents plus ``kb-internal/*``. Documents are
compared by SHA-256, so an unchanged pass performs zero embedding calls and does
not touch ``meta.built_at``. A different embedder id or dimension triggers a
full rebuild.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Literal

from clinic_whatsapp_agent.adapters.knowledge.chunking import (
    ClassificationError,
    ParsedDocument,
    parse_markdown_document,
)
from clinic_whatsapp_agent.adapters.knowledge.pdf import (
    parse_pdf_document,
    parse_pdf_metadata,
)
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.application.ports import EmbeddingsPort, IndexReport

__all__ = [
    "KnowledgeScope",
    "bundled_sources",
    "ingest",
    "scope_documents",
]

KnowledgeScope = Literal["public", "operator"]
_SCOPES = ("public", "operator")


def _sample_root() -> Traversable:
    from importlib.resources import files  # noqa: PLC0415

    return files("clinic_whatsapp_agent.sample_data")


def _markdown_documents(directory: Traversable, *, relative: str) -> list[ParsedDocument]:
    documents: list[ParsedDocument] = []
    for entry in sorted(directory.iterdir(), key=lambda item: item.name):
        if entry.name.endswith(".md") and entry.is_file():
            text = entry.read_text(encoding="utf-8")
            documents.append(parse_markdown_document(text, path=f"{relative}/{entry.name}"))
    return documents


def _pdf_documents(directory: Traversable) -> list[ParsedDocument]:
    documents: list[ParsedDocument] = []
    for entry in sorted(directory.iterdir(), key=lambda item: item.name):
        if not entry.name.endswith(".pdf") or not entry.is_file():
            continue
        metadata_entry = directory.joinpath(f"{entry.name}.yaml")
        if not metadata_entry.is_file():
            raise ClassificationError(f"{entry.name} has no sidecar metadata")
        metadata = parse_pdf_metadata(metadata_entry.read_text(encoding="utf-8"))
        documents.append(
            parse_pdf_document(
                entry.read_bytes(),
                path=f"pdf/{entry.name}",
                metadata=metadata,
            )
        )
    return documents


def bundled_sources(scope: KnowledgeScope) -> list[ParsedDocument]:
    """Load the packaged public documents (and the internal one for operators)."""
    if scope not in _SCOPES:
        raise ValueError(f"unknown knowledge scope: {scope}")
    root = _sample_root()
    documents = _markdown_documents(root.joinpath("kb"), relative="kb")
    known_ids = {document.id for document in documents}
    for pdf in _pdf_documents(root.joinpath("pdf")):
        # ``cuidados-post-extraccion`` exists both as Markdown and as a PDF
        # (D18 generates the PDF from the same source); keep both indexed with
        # unique ids so neither silently replaces the other.
        unique = replace(pdf, id=f"{pdf.id}-pdf") if pdf.id in known_ids else pdf
        known_ids.add(unique.id)
        documents.append(unique)
    if scope == "operator":
        documents.extend(_markdown_documents(root.joinpath("kb-internal"), relative="kb-internal"))
    return documents


def scope_documents(scope: str, sources: Sequence[ParsedDocument]) -> list[ParsedDocument]:
    """Validate the classification of every source for ``scope``."""
    if scope not in _SCOPES:
        raise ValueError(f"unknown knowledge scope: {scope}")
    selected: list[ParsedDocument] = []
    for document in sources:
        if scope == "public" and document.classification != "public":
            raise ClassificationError(
                f"document {document.id!r} is {document.classification!r}; "
                "the patient index accepts only public documents"
            )
        selected.append(document)
    return selected


async def ingest(
    scope: str,
    sources: Sequence[ParsedDocument],
    embedder: EmbeddingsPort,
    db_path: Path,
    *,
    now: datetime | None = None,
) -> IndexReport:
    """Upsert ``sources`` into the index at ``db_path`` and report the outcome."""
    documents = scope_documents(scope, sources)
    index = SqliteKnowledgeIndex(db_path)
    index.open()
    try:
        meta = index.meta()
        dimension = int(embedder.dimension)
        rebuilt = (
            not meta
            or meta.get("embedder_id") != embedder.embedder_id
            or meta.get("dimension") != str(dimension)
        )
        if rebuilt:
            index.reset(embedder_id=embedder.embedder_id, dimension=dimension)
        else:
            index.ensure_schema(dimension, embedder.embedder_id)

        skipped = 0
        embedded_documents = 0
        embed_calls = 0
        changed = rebuilt

        incoming_ids = {document.id for document in documents}
        for stale_id in sorted(index.document_ids() - incoming_ids):
            index.delete_document(stale_id)
            changed = True

        for document in documents:
            if not rebuilt and index.document_sha256(document.id) == document.sha256:
                skipped += 1
                continue
            texts = [chunk.text for chunk in document.chunks]
            vectors: list[list[float]] = []
            if texts:
                vectors = await embedder.embed(texts)
                embed_calls += 1
            index.upsert_document(document, vectors)
            embedded_documents += 1
            changed = True

        if changed:
            index.set_meta({"built_at": (now or datetime.now(UTC)).isoformat()})

        statistics = index.stats()
        dimension_value = int(str(statistics.get("dimension") or dimension))
        return IndexReport(
            scope=scope,
            embedder_id=embedder.embedder_id,
            dimension=dimension_value,
            documents=index.document_count(),
            chunks=index.chunk_count(),
            skipped_documents=skipped,
            embedded_documents=embedded_documents,
            embed_calls=embed_calls,
            rebuilt=rebuilt,
        )
    finally:
        index.close()
