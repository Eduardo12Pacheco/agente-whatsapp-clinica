"""Reminder quick-reply parser (D23)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.application.services.quick_reply import (
    QuickReplyAction,
    QuickReplyParser,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1", QuickReplyAction.CONFIRM),
        ("Confirmar", QuickReplyAction.CONFIRM),
        ("sí", QuickReplyAction.CONFIRM),
        ("2", QuickReplyAction.RESCHEDULE),
        ("Quiero reprogramar", None),
        ("reprogramar", QuickReplyAction.RESCHEDULE),
        ("3", QuickReplyAction.CANCEL),
        ("Anular", QuickReplyAction.CANCEL),
        ("gracias", None),
    ],
)
def test_parse(text: str, expected: QuickReplyAction | None) -> None:
    assert QuickReplyParser().parse(text) is expected
