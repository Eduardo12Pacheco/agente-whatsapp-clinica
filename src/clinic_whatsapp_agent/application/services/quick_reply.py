"""Deterministic reminder quick-reply parser (D23/S52)."""

from __future__ import annotations

from enum import StrEnum

from clinic_whatsapp_agent.domain.text import normalize

__all__ = [
    "QuickReplyAction",
    "QuickReplyParser",
    "render_quick_replies_text",
]


class QuickReplyAction(StrEnum):
    """Actions a patient can request from a reminder."""

    CONFIRM = "confirm"
    RESCHEDULE = "reschedule"
    CANCEL = "cancel"


_PATTERNS: dict[QuickReplyAction, frozenset[str]] = {
    QuickReplyAction.CONFIRM: frozenset({"1", "confirmar", "confirmo", "si", "sí"}),
    QuickReplyAction.RESCHEDULE: frozenset({"2", "reprogramar", "cambiar", "otra fecha"}),
    QuickReplyAction.CANCEL: frozenset({"3", "cancelar", "anular"}),
}


class QuickReplyParser:
    """Parse the reminder replies of D23 (digits and words).

    Matching is an exact-token match after accent folding and punctuation
    trimming, so ``"1 de diciembre"`` stays free text even while a reminder is
    open. Replies are only parsed while the conversation has an open reminder.
    """

    def parse(self, text: str, *, has_open_reminder: bool) -> QuickReplyAction | None:
        """Return the requested action, or ``None`` for free text."""
        if not has_open_reminder:
            return None
        cleaned = normalize(text).strip(" .!¡?¿,;:")
        for action, patterns in _PATTERNS.items():
            if cleaned in patterns:
                return action
        return None


def render_quick_replies_text(replies: tuple[str, ...]) -> str:
    """Render numbered quick replies for channels without button support (S52)."""
    return "  ".join(f"{index}) {label}" for index, label in enumerate(replies, start=1))
