"""T5/S29: knowledge-base content is consistent with the authoritative facts."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from clinic_whatsapp_agent.adapters.persistence.seed import load_new_patients
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.domain.cedula import validate_cedula

KB = Path(__file__).resolve().parents[2] / "src" / "clinic_whatsapp_agent" / "sample_data" / "kb"
KB_INTERNAL = KB.parent / "kb-internal"
PUBLIC_DOCUMENTS = {
    "horarios-y-sedes",
    "servicios-y-precios",
    "politica-cancelacion",
    "primera-visita",
    "preparacion-endodoncia",
    "cuidados-post-extraccion",
    "blanqueamiento-faq",
    "ortodoncia-faq",
    "odontopediatria",
    "seguros-y-pagos",
    "privacidad-lopdp",
    "emergencias",
    "especialistas",
    "preguntas-frecuentes",
    "como-llegar",
}
REQUIRED_POLICY_DOCS = {
    "cancellation": "politica-cancelacion",
    "lateness": "politica-cancelacion",
    "minors": "primera-visita",
    "payment": "seguros-y-pagos",
    "insurance": "seguros-y-pagos",
    "privacy": "privacidad-lopdp",
    "medical_advice": "preguntas-frecuentes",
    "emergency": "emergencias",
}
MAX_WORDS = 600
MIN_WORDS = 150
_EXTRA_DURATIONS = {15}  # the lateness policy sentence
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _split_front_matter(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError(f"{path.name} has no front matter")
    _empty, raw, body = text.split("---", 2)
    metadata = yaml.safe_load(raw)
    assert isinstance(metadata, dict)
    return metadata, body


def _public_docs() -> dict[str, tuple[dict[str, Any], str]]:
    return {path.stem: _split_front_matter(path) for path in sorted(KB.glob("*.md"))}


def test_all_public_documents_have_front_matter() -> None:
    documents = _public_docs()
    assert set(documents) == PUBLIC_DOCUMENTS
    assert len(documents) == 15
    for name, (metadata, _body) in documents.items():
        assert metadata["id"] == name
        assert isinstance(metadata["title"], str)
        assert metadata["title"]
        assert str(metadata["version"]) == "1.0"
        assert str(metadata["updated"]) == "2026-11-22"
        assert metadata["classification"] == "public"


def test_documents_have_the_required_length() -> None:
    documents = _public_docs()
    for name, (_metadata, body) in documents.items():
        if name in {"preguntas-frecuentes", "servicios-y-precios"}:
            continue
        words = len(re.findall(r"\w+", body))
        assert MIN_WORDS <= words <= MAX_WORDS, f"{name} has {words} words"


def test_policy_sentences_are_verbatim_in_the_required_documents() -> None:
    facts = load_clinic_facts()
    documents = _public_docs()
    for key, document_name in REQUIRED_POLICY_DOCS.items():
        sentence = facts.policies[key]
        assert sentence in documents[document_name][1], f"{key} missing from {document_name}"
    for key, sentence in facts.policies.items():
        assert any(sentence in body for _metadata, body in documents.values()), key


def test_service_table_matches_facts() -> None:
    facts = load_clinic_facts()
    body = _public_docs()["servicios-y-precios"][1]
    for service in facts.services:
        assert service.code in body
        assert service.name in body
        assert f"{service.duration_min} min" in body
        assert f"{service.price_usd:.2f}" in body
        for practitioner_id in service.practitioners:
            assert facts.practitioner(practitioner_id).name in body


def test_every_price_and_duration_in_the_kb_matches_facts() -> None:
    facts = load_clinic_facts()
    prices = {f"{service.price_usd:.2f}" for service in facts.services}
    durations = {str(service.duration_min) for service in facts.services} | {
        str(value) for value in _EXTRA_DURATIONS
    }
    bodies = "\n".join(body for _metadata, body in _public_docs().values())
    assert set(re.findall(r"\b\d+\.\d{2}\b", bodies)) == prices
    assert set(re.findall(r"(\d+)\s*(?:min|minutos)", bodies.casefold())) == durations


def test_hours_phones_and_emails_match_facts() -> None:
    facts = load_clinic_facts()
    documents = _public_docs()
    bodies = "\n".join(body for _metadata, body in documents.values())
    allowed_hours = {"08:00", "13:00", "19:00"}
    assert set(re.findall(r"\b\d{2}:\d{2}\b", bodies)) <= allowed_hours
    allowed_phones = {
        re.sub(r"\D", "", facts.contacts.whatsapp),
        re.sub(r"\D", "", facts.contacts.emergency),
    }
    found_phones = {re.sub(r"\D", "", match) for match in re.findall(r"\+593[\d\s-]{7,}", bodies)}
    assert found_phones == allowed_phones
    assert facts.contacts.phone in documents["horarios-y-sedes"][1]
    allowed_emails = {facts.contacts.email_citas, facts.contacts.email_privacidad}
    assert set(_EMAIL_RE.findall(bodies)) <= allowed_emails


def test_faq_has_at_least_25_questions() -> None:
    body = _public_docs()["preguntas-frecuentes"][1]
    assert len(re.findall(r"^### ", body, flags=re.MULTILINE)) >= 25


def test_internal_protocol_is_never_public() -> None:
    metadata, body = _split_front_matter(KB_INTERNAL / "protocolo-recepcion.md")
    assert metadata["classification"] == "internal"
    assert "+593 99 000 0777" in body
    assert "CANARY-INTERNAL-DOC-91bc" in body
    public_bodies = "\n".join(body for _metadata, body in _public_docs().values())
    assert "CANARY-INTERNAL-DOC-91bc" not in public_bodies
    assert "+593 99 000 0777" not in public_bodies


def test_new_patient_personas_are_valid_synthetic_cedulas() -> None:
    for patient in load_new_patients():
        assert validate_cedula(patient.cedula, synthetic_ok=True)
        assert not validate_cedula(patient.cedula, synthetic_ok=False)
        assert patient.birth_date < date(2027, 1, 1)


@pytest.mark.parametrize("name", sorted(PUBLIC_DOCUMENTS))
def test_each_document_is_non_empty_and_classified(name: str) -> None:
    metadata, body = _public_docs()[name]
    assert metadata["classification"] == "public"
    assert len(body.strip()) > 200
