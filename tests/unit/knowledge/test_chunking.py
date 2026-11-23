"""Markdown front-matter parsing and deterministic chunking (D9)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.adapters.knowledge.chunking import (
    MAX_CHUNK_CHARS,
    KnowledgeError,
    parse_front_matter,
    parse_markdown_document,
)

FRONT_MATTER = (
    "---\n"
    "id: demo\n"
    'title: "Documento demo"\n'
    'version: "1.0"\n'
    "updated: 2026-11-22\n"
    "classification: public\n"
    "---\n"
)


def test_parse_front_matter_returns_metadata_and_body() -> None:
    metadata, body = parse_front_matter(FRONT_MATTER + "# Demo\n\nHola.\n")
    assert metadata["id"] == "demo"
    assert metadata["classification"] == "public"
    assert body == "# Demo\n\nHola.\n"


def test_missing_front_matter_is_rejected() -> None:
    with pytest.raises(KnowledgeError):
        parse_front_matter("# Sin front matter\n")


def test_missing_required_key_is_rejected() -> None:
    text = "---\nid: demo\ntitle: Demo\nversion: '1.0'\n---\n# Demo\n"
    with pytest.raises(KnowledgeError, match=r"updated|classification"):
        parse_markdown_document(text, path="kb/demo.md")


def test_document_splits_on_headings_and_prefixes_title() -> None:
    document = parse_markdown_document(
        FRONT_MATTER
        + "# Documento demo\n\nIntroducción general.\n\n"
        + "## Horarios\n\nAbrimos a las 08:00.\n\n"
        + "## Precios\n\nLa limpieza cuesta 40.00.\n",
        path="kb/demo.md",
    )
    assert document.id == "demo"
    assert document.title == "Documento demo"
    assert document.classification == "public"
    assert document.sha256
    headings = [chunk.heading for chunk in document.chunks]
    assert headings == ["", "Horarios", "Precios"]
    assert document.chunks[1].text.startswith("Documento demo — Horarios\n")
    assert "40.00" in document.chunks[2].text
    # The H1 title is not duplicated inside a chunk body.
    assert "# Documento demo" not in document.chunks[0].text


def test_faq_document_yields_one_chunk_per_question() -> None:
    document = parse_markdown_document(
        FRONT_MATTER
        + "# Preguntas frecuentes\n\n"
        + "### ¿A qué hora abren?\n\nA las 08:00.\n\n"
        + "### ¿Atienden los domingos?\n\nNo.\n\n"
        + "### ¿Cuánto cuesta una limpieza?\n\n40.00.\n",
        path="kb/preguntas-frecuentes.md",
    )
    assert len(document.chunks) == 3
    assert [chunk.heading for chunk in document.chunks] == [
        "¿A qué hora abren?",
        "¿Atienden los domingos?",
        "¿Cuánto cuesta una limpieza?",
    ]


def test_long_section_is_split_on_paragraphs_with_overlap() -> None:
    paragraph = "Frase de relleno con información clínica suficiente. " * 3
    body = "\n\n".join(f"Párrafo {index}: {paragraph}" for index in range(8))
    document = parse_markdown_document(
        FRONT_MATTER + f"# Título\n\n## Sección larga\n\n{body}\n",
        path="kb/largo.md",
    )
    assert len(document.chunks) > 1
    for chunk in document.chunks:
        payload = chunk.text.split("\n", 1)[1]
        assert len(payload) <= MAX_CHUNK_CHARS
    # One paragraph of overlap: the first paragraph of chunk N+1 is the last of N.
    first_body = document.chunks[0].text.split("\n", 1)[1]
    overlap = first_body.split("\n\n")[-1]
    assert overlap in document.chunks[1].text


def test_empty_document_still_yields_one_title_chunk() -> None:
    document = parse_markdown_document(FRONT_MATTER + "# Solo título\n", path="kb/vacio.md")
    assert len(document.chunks) == 1
    assert document.chunks[0].text == "Documento demo"


def test_document_digest_is_stable_and_content_sensitive() -> None:
    first = parse_markdown_document(FRONT_MATTER + "## Uno\n\nA\n", path="kb/a.md")
    second = parse_markdown_document(FRONT_MATTER + "## Uno\n\nA\n", path="kb/a.md")
    changed = parse_markdown_document(FRONT_MATTER + "## Uno\n\nB\n", path="kb/a.md")
    assert first.sha256 == second.sha256
    assert first.sha256 != changed.sha256
