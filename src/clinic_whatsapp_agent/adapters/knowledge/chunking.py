"""Markdown front-matter parsing and deterministic chunking (D9).

The parser is pure: it receives document text and returns an immutable
:class:`ParsedDocument` whose chunks are ready to embed. Chunking splits on
``##``/``###`` headings, keeps one chunk per FAQ question, and slices sections
longer than 900 characters on paragraph boundaries with one paragraph of
overlap.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

import yaml

__all__ = [
    "MAX_CHUNK_CHARS",
    "ClassificationError",
    "KnowledgeError",
    "ParsedChunk",
    "ParsedDocument",
    "chunk_document_body",
    "parse_front_matter",
    "parse_markdown_document",
    "sha256_hex",
]

MAX_CHUNK_CHARS = 900
REQUIRED_FRONT_MATTER = ("id", "title", "version", "updated", "classification")

_FRONT_MATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", re.DOTALL)
_HEADING_RE = re.compile(r"^#{2,6}[ \t]+(.+?)[ \t]*$")
_TITLE_RE = re.compile(r"^#[ \t]+.+$")
_PARAGRAPH_SPLIT_RE = re.compile(r"\n[ \t]*\n")


class KnowledgeError(RuntimeError):
    """Base error for knowledge ingestion and retrieval."""


class ClassificationError(KnowledgeError):
    """A document's classification is not allowed in the target index scope."""


@dataclass(frozen=True, slots=True)
class ParsedChunk:
    """One chunk of a parsed document with its 0-based position."""

    ordinal: int
    heading: str
    text: str


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """A document ready for indexing, including its chunk list."""

    id: str
    title: str
    version: str
    updated: str
    classification: str
    path: str
    sha256: str
    chunks: tuple[ParsedChunk, ...]


def sha256_hex(data: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split a Markdown document into YAML front matter and body."""
    match = _FRONT_MATTER_RE.match(text)
    if match is None:
        raise KnowledgeError("document is missing its YAML front matter")
    try:
        loaded = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:  # pragma: no cover - defensive
        raise KnowledgeError(f"invalid YAML front matter: {exc}") from exc
    if not isinstance(loaded, dict):
        raise KnowledgeError("front matter must be a YAML mapping")
    metadata = {str(key): value for key, value in loaded.items()}
    missing = [key for key in REQUIRED_FRONT_MATTER if key not in metadata]
    if missing:
        raise KnowledgeError(f"front matter is missing: {', '.join(missing)}")
    return metadata, text[match.end() :]


def _metadata_text(metadata: dict[str, Any], key: str) -> str:
    value = metadata[key]
    if value is None:
        return ""
    return str(value)


def _hard_split(text: str, limit: int) -> list[str]:
    """Split ``text`` on whitespace so every piece is at most ``limit`` chars."""
    if len(text) <= limit:
        return [text]
    pieces: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in text.split():
        extra = len(word) + (1 if current else 0)
        if current and current_len + extra > limit:
            pieces.append(" ".join(current))
            current = []
            current_len = 0
        token = word
        while not current and len(token) > limit:
            pieces.append(token[:limit])
            token = token[limit:]
        current.append(token)
        current_len += len(token) + (1 if len(current) > 1 else 0)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _split_section(body: str) -> list[str]:
    """Split a section body into <=900-char pieces with paragraph overlap."""
    stripped = body.strip()
    if not stripped:
        return []
    if len(stripped) <= MAX_CHUNK_CHARS:
        return [stripped]
    paragraphs: list[str] = []
    for paragraph in _PARAGRAPH_SPLIT_RE.split(stripped):
        cleaned = paragraph.strip()
        if cleaned:
            paragraphs.extend(_hard_split(cleaned, MAX_CHUNK_CHARS))
    pieces: list[str] = []
    current: list[str] = []
    for paragraph in paragraphs:
        candidate = "\n\n".join([*current, paragraph])
        if current and len(candidate) > MAX_CHUNK_CHARS:
            pieces.append("\n\n".join(current))
            overlap = current[-1]
            current = [overlap] if len(overlap) + len(paragraph) + 2 <= MAX_CHUNK_CHARS else []
        current.append(paragraph)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def _render_chunk(title: str, heading: str, body: str) -> str:
    prefix = f"{title} — {heading}" if heading else title
    return f"{prefix}\n{body}"


def chunk_document_body(title: str, body: str, *, doc_id: str = "") -> tuple[ParsedChunk, ...]:
    """Chunk a heading-structured document body (Markdown or extracted PDF text)."""
    sections: list[tuple[str, list[str]]] = []
    heading = ""
    buffer: list[str] = []

    def flush() -> None:
        if any(line.strip() for line in buffer):
            sections.append((heading, list(buffer)))
        buffer.clear()

    for line in body.splitlines():
        if _TITLE_RE.match(line):
            # The H1 is the document title already carried by the front matter.
            continue
        match = _HEADING_RE.match(line)
        if match is not None:
            flush()
            heading = match.group(1).strip()
        else:
            buffer.append(line)
    flush()

    chunks: list[ParsedChunk] = []
    for section_heading, lines in sections:
        section_body = "\n".join(lines).strip()
        for piece in _split_section(section_body):
            chunks.append(
                ParsedChunk(
                    ordinal=len(chunks),
                    heading=section_heading,
                    text=_render_chunk(title, section_heading, piece),
                )
            )
    if not chunks and doc_id:
        # A document with only a title still yields one (empty-body) chunk so
        # that its presence and classification are visible in the index.
        chunks.append(ParsedChunk(ordinal=0, heading="", text=title))
    return tuple(chunks)


def _document_from_metadata(
    metadata: dict[str, Any],
    body: str,
    *,
    path: str,
    sha256: str,
) -> ParsedDocument:
    doc_id = _metadata_text(metadata, "id")
    title = _metadata_text(metadata, "title")
    version = _metadata_text(metadata, "version")
    updated = _metadata_text(metadata, "updated")
    classification = _metadata_text(metadata, "classification")
    if not doc_id or not title:
        raise KnowledgeError("front matter requires non-empty id and title")
    chunks = chunk_document_body(title, body, doc_id=doc_id)
    return ParsedDocument(
        id=doc_id,
        title=title,
        version=version,
        updated=updated,
        classification=classification,
        path=path,
        sha256=sha256,
        chunks=chunks,
    )


def parse_markdown_document(text: str, *, path: str) -> ParsedDocument:
    """Parse one Markdown document with YAML front matter into chunks."""
    metadata, body = parse_front_matter(text)
    return _document_from_metadata(
        metadata,
        body,
        path=path,
        sha256=sha256_hex(text.encode("utf-8")),
    )
