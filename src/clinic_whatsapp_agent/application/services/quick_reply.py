"""Deterministic reminder quick-reply parser (D23/S52; fully wired in T11)."""

from __future__ import annotations

from enum import StrEnum

from clinic_whatsapp_agent.domain.text import normalize

__all__ = ["QuickReplyAction", "QuickReplyParser"]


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
    """Parse the reminder replies of D23 (digits and words)."""

    def parse(self, text: str) -> QuickReplyAction | None:
        """Return the requested action, or ``None`` for free text."""
        cleaned = normalize(text).strip(" .!¡?¿,;:")
        for action, patterns in _PATTERNS.items():
            if cleaned in patterns:
                return action
        return None
