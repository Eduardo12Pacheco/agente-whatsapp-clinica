"""Deterministic summaries never copy PII (D14)."""

from __future__ import annotations

from clinic_whatsapp_agent.application.services.summarizer import ConversationSummarizer


def test_summary_lists_intent_tools_and_dates() -> None:
    summary = ConversationSummarizer().summarize(
        intent="booking",
        tools=["find_available_slots", "book_appointment"],
        dates=["2026-12-02", "2026-12-02"],
    )
    assert "intención booking" in summary
    assert "búsqueda de horarios" in summary
    assert "reserva de cita" in summary
    assert "2026-12-02" in summary
    assert summary.endswith("sin datos personales.")


def test_summary_redacts_pii_and_keeps_previous() -> None:
    summary = ConversationSummarizer().summarize(
        intent="faq",
        tools=["search_knowledge"],
        dates=["+593 99 000 1001"],
        previous="Resumen previo.",
    )
    assert summary.startswith("Resumen previo.")
    assert "99 000 1001" not in summary
