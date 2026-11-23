"""Reminder quick-reply parser (D23/S52)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.application.services.quick_reply import (
    QuickReplyAction,
    QuickReplyParser,
    render_quick_replies_text,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1", QuickReplyAction.CONFIRM),
        ("Confirmar", QuickReplyAction.CONFIRM),
        ("sí", QuickReplyAction.CONFIRM),
        ("  SÍ.  ", QuickReplyAction.CONFIRM),
        ("2", QuickReplyAction.RESCHEDULE),
        ("Quiero reprogramar", None),
        ("reprogramar", QuickReplyAction.RESCHEDULE),
        ("otra fecha", QuickReplyAction.RESCHEDULE),
        ("3", QuickReplyAction.CANCEL),
        ("Anular", QuickReplyAction.CANCEL),
        ("gracias", None),
        # Exact-token matching: a date is free text, never a quick reply.
        ("1 de diciembre", None),
        ("2 de diciembre a las 10", None),
    ],
)
def test_parse(text: str, expected: QuickReplyAction | None) -> None:
    assert QuickReplyParser().parse(text, has_open_reminder=True) is expected


@pytest.mark.parametrize("text", ["1", "confirmar", "2", "3", "anular"])
def test_no_open_reminder_never_matches(text: str) -> None:
    assert QuickReplyParser().parse(text, has_open_reminder=False) is None


def test_webjs_rendering_of_quick_replies() -> None:
    assert (
        render_quick_replies_text(("Confirmar", "Reprogramar", "Cancelar"))
        == "1) Confirmar  2) Reprogramar  3) Cancelar"
    )
