"""PDF text extraction for the bundled knowledge documents (D9).

The three sample PDFs are generated from Markdown by a committed script and
shipped with a small sidecar YAML file that carries their front matter
(``classification: public``), because PDFs do not store our classification tags.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import yaml
from pypdf import PdfReader

from clinic_whatsapp_agent.adapters.knowledge.chunking import (
    REQUIRED_FRONT_MATTER,
    KnowledgeError,
    ParsedDocument,
    chunk_document_body,
    sha256_hex,
)

__all__ = ["PdfError", "extract_pdf_text", "parse_pdf_document", "parse_pdf_metadata"]


class PdfError(KnowledgeError):
    """A PDF could not be read or is missing its sidecar metadata."""


def extract_pdf_text(data: bytes) -> list[str]:
    """Return the extracted text of every page of ``data``."""
    try:
        reader = PdfReader(BytesIO(data))
        return [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # pypdf raises several unrelated exception types
        raise PdfError(f"cannot read PDF: {exc}") from exc


def _paragraphize(pages: list[str]) -> str:
    """Turn extracted page text (hard-wrapped lines) into paragraph blocks."""
    blocks: list[str] = []
    for page in pages:
        cleaned_lines = [line.strip() for line in page.splitlines()]
        text = "\n".join(cleaned_lines).strip()
        if text:
            blocks.append(text)
    return "\n\n".join(blocks)


def parse_pdf_metadata(text: str) -> dict[str, Any]:
    """Parse the sidecar YAML metadata of a PDF document."""
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PdfError(f"invalid PDF metadata: {exc}") from exc
    if not isinstance(loaded, dict):
        raise PdfError("PDF metadata must be a YAML mapping")
    metadata = {str(key): value for key, value in loaded.items()}
    missing = [key for key in REQUIRED_FRONT_MATTER if key not in metadata]
    if missing:
        raise PdfError(f"PDF metadata is missing: {', '.join(missing)}")
    return metadata


def parse_pdf_document(data: bytes, *, path: str, metadata: dict[str, Any]) -> ParsedDocument:
    """Extract and chunk a PDF using its sidecar metadata."""
    missing = [key for key in REQUIRED_FRONT_MATTER if key not in metadata]
    if missing:
        raise PdfError(f"PDF metadata is missing: {', '.join(missing)}")
    title = str(metadata["title"])
    doc_id = str(metadata["id"])
    body = _paragraphize(extract_pdf_text(data))
    chunks = chunk_document_body(title, body, doc_id=doc_id)
    return ParsedDocument(
        id=doc_id,
        title=title,
        version=str(metadata["version"]),
        updated=str(metadata["updated"]),
        classification=str(metadata["classification"]),
        path=path,
        sha256=sha256_hex(data),
        chunks=chunks,
    )
