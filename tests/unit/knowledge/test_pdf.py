"""PDF text extraction and sidecar metadata (D9)."""

from __future__ import annotations

from importlib.resources import files

import pytest

from clinic_whatsapp_agent.adapters.knowledge.pdf import (
    PdfError,
    extract_pdf_text,
    parse_pdf_document,
    parse_pdf_metadata,
)

_PDF_ROOT = files("clinic_whatsapp_agent.sample_data").joinpath("pdf")


def _pdf(name: str) -> bytes:
    return _PDF_ROOT.joinpath(f"{name}.pdf").read_bytes()


def _metadata(name: str) -> dict[str, object]:
    return parse_pdf_metadata(_PDF_ROOT.joinpath(f"{name}.pdf.yaml").read_text(encoding="utf-8"))


def test_extract_pdf_text_reads_the_bundled_price_list() -> None:
    pages = extract_pdf_text(_pdf("lista-de-precios"))
    assert len(pages) == 1
    assert "40.00" in pages[0]
    assert "Limpieza dental" in pages[0]


def test_parse_pdf_document_uses_sidecar_classification_and_title() -> None:
    document = parse_pdf_document(
        _pdf("lista-de-precios"),
        path="pdf/lista-de-precios.pdf",
        metadata=_metadata("lista-de-precios"),
    )
    assert document.id == "lista-de-precios"
    assert document.title == "Lista de precios"
    assert document.classification == "public"
    assert document.sha256
    assert document.chunks
    assert any("40.00" in chunk.text for chunk in document.chunks)


def test_pdf_metadata_requires_every_front_matter_key() -> None:
    with pytest.raises(PdfError):
        parse_pdf_metadata("id: demo\ntitle: Demo\n")


def test_parse_pdf_document_rejects_incomplete_metadata() -> None:
    with pytest.raises(PdfError):
        parse_pdf_document(
            _pdf("lista-de-precios"),
            path="pdf/x.pdf",
            metadata={"id": "x", "title": "X"},
        )
