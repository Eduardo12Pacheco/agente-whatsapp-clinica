"""System prompt rendering (D36/S2): policies verbatim and no PII."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.application.graph.prompts import (
    CANARY_LINE,
    load_system_prompt_template,
    render_system_prompt,
)

_TZ = timezone(timedelta(hours=-5))


def test_template_carries_the_system_prompt_canary() -> None:
    template = load_system_prompt_template()
    assert CANARY_LINE in template


def test_rendered_prompt_quotes_every_policy_sentence_verbatim() -> None:
    facts = load_clinic_facts()
    rendered = render_system_prompt(
        facts,
        now_local=datetime(2026, 12, 1, 9, 0, tzinfo=_TZ),
        verification_status="anonymous",
        summary="",
    )
    for sentence in facts.policies.values():
        assert sentence in rendered


def test_rendered_prompt_contains_state_without_any_p1_p2_value() -> None:
    facts = load_clinic_facts()
    rendered = render_system_prompt(
        facts,
        now_local=datetime(2026, 12, 2, 10, 0, tzinfo=_TZ),
        verification_status="verified",
        summary="El paciente pidió una limpieza.",
    )
    assert "2026-12-02 10:00" in rendered
    assert "verified" in rendered
    assert "El paciente pidió una limpieza." in rendered
    assert "P0001" not in rendered
