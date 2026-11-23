"""T5: the three committed sample PDFs are deterministic and facts-consistent."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from pypdf import PdfReader

from clinic_whatsapp_agent.application.facts import load_clinic_facts

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DATA = ROOT / "src" / "clinic_whatsapp_agent" / "sample_data"
PDF_DIR = SAMPLE_DATA / "pdf"
PDF_NAMES = ("lista-de-precios", "guia-de-seguros", "cuidados-post-extraccion")


def _builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_sample_pdfs", ROOT / "scripts" / "build_sample_pdfs.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(name: str) -> str:
    reader = PdfReader(PDF_DIR / f"{name}.pdf")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_all_pdfs_exist_with_public_metadata() -> None:
    for name in PDF_NAMES:
        assert (PDF_DIR / f"{name}.pdf").exists()
        metadata = yaml.safe_load((PDF_DIR / f"{name}.pdf.yaml").read_text(encoding="utf-8"))
        assert metadata["id"] == name
        assert metadata["classification"] == "public"
        assert str(metadata["version"]) == "1.0"
        assert str(metadata["updated"]) == "2026-11-22"


def test_pdfs_regenerate_byte_identically(tmp_path: Path) -> None:
    module = _builder()
    generated = module.build_all(tmp_path)
    assert sorted(path.name for path in generated) == sorted(f"{name}.pdf" for name in PDF_NAMES)
    for path in generated:
        committed = PDF_DIR / path.name
        assert path.read_bytes() == committed.read_bytes(), path.name
    assert module.main(["--check"]) == 0


def test_price_list_pdf_contains_every_service_and_price() -> None:
    facts = load_clinic_facts()
    text = _text("lista-de-precios")
    assert "40.00" in text
    assert "Limpieza" in text
    for service in facts.services:
        assert service.code in text
        assert f"{service.price_usd:.2f}" in text
        assert f"{service.duration_min} min" in text


def test_pdf_policy_sentences_are_verbatim() -> None:
    facts = load_clinic_facts()
    insurance = " ".join(_text("guia-de-seguros").split())
    assert " ".join(facts.policies["payment"].split()) in insurance
    assert " ".join(facts.policies["insurance"].split()) in insurance
    post_extraction = " ".join(_text("cuidados-post-extraccion").split())
    assert " ".join(facts.policies["emergency"].split()) in post_extraction


def test_pdf_numbers_match_facts() -> None:
    facts = load_clinic_facts()
    prices = {f"{service.price_usd:.2f}" for service in facts.services}
    durations = {str(service.duration_min) for service in facts.services}
    for name in PDF_NAMES:
        text = _text(name)
        assert set(re.findall(r"\b\d+\.\d{2}\b", text)) <= prices
        assert set(re.findall(r"(\d+)\s*min", text)) <= durations


def test_pdf_sources_are_non_empty() -> None:
    for name in PDF_NAMES:
        source = SAMPLE_DATA / "pdf_src" / f"{name}.md"
        assert source.exists()
        assert len(source.read_text(encoding="utf-8")) > 200


@pytest.mark.parametrize("name", PDF_NAMES)
def test_pdf_pages_are_letter_sized(name: str) -> None:
    reader = PdfReader(PDF_DIR / f"{name}.pdf")
    for page in reader.pages:
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        assert round(width) == 612
        assert round(height) == 792
