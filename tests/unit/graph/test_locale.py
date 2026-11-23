"""Locale copy must quote the authoritative policy sentences (S2/S10/S9)."""

from __future__ import annotations

from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.locale.es_EC import MSG


def test_locale_policy_sentences_match_facts_byte_for_byte() -> None:
    facts = load_clinic_facts()
    assert MSG.privacy == facts.policies["privacy"]
    assert MSG.medical_advice == facts.policies["medical_advice"]
    assert MSG.emergency_notice == facts.policies["emergency"]


def test_first_contact_message_contains_disclosure_and_privacy_without_raw_name() -> None:
    assert "asistente de inteligencia artificial" in MSG.greeting_first
    assert MSG.privacy in MSG.greeting_first
    assert "P0001" not in MSG.greeting_first
