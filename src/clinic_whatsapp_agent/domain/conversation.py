"""Conversation ownership state machine (D14/S12).

Every transition of ``conversations.status`` goes through :func:`transition`, so
an illegal jump (for example closing a conversation that a human already owns
back to the bot) fails loudly instead of silently corrupting the inbox.
"""

from __future__ import annotations

from clinic_whatsapp_agent.domain.errors import DomainError
from clinic_whatsapp_agent.domain.models import ConversationStatus

__all__ = ["ALLOWED_TRANSITIONS", "ConversationStateMachine", "InvalidTransition"]

#: Statuses reachable from each status. Re-entering the same status is a no-op.
ALLOWED_TRANSITIONS: dict[ConversationStatus, frozenset[ConversationStatus]] = {
    ConversationStatus.BOT: frozenset(
        {
            ConversationStatus.BOT,
            ConversationStatus.HUMAN,
            ConversationStatus.PENDING_APPROVAL,
            ConversationStatus.LOCKED,
            ConversationStatus.CLOSED,
        }
    ),
    ConversationStatus.HUMAN: frozenset(
        {ConversationStatus.HUMAN, ConversationStatus.BOT, ConversationStatus.CLOSED}
    ),
    ConversationStatus.PENDING_APPROVAL: frozenset(
        {
            ConversationStatus.PENDING_APPROVAL,
            ConversationStatus.BOT,
            ConversationStatus.HUMAN,
            ConversationStatus.CLOSED,
        }
    ),
    ConversationStatus.LOCKED: frozenset(
        {ConversationStatus.LOCKED, ConversationStatus.BOT, ConversationStatus.HUMAN}
    ),
    ConversationStatus.CLOSED: frozenset({ConversationStatus.CLOSED, ConversationStatus.BOT}),
}


class InvalidTransition(DomainError):
    """Raised when a conversation status cannot move to the requested status."""

    def __init__(self, current: ConversationStatus, target: ConversationStatus) -> None:
        self.current = current
        self.target = target
        super().__init__(f"conversation cannot move from {current.value} to {target.value}")


class ConversationStateMachine:
    """Pure helper that validates conversation status transitions."""

    @staticmethod
    def can_transition(current: ConversationStatus, target: ConversationStatus) -> bool:
        """Return whether ``current`` may move to ``target``."""
        return target in ALLOWED_TRANSITIONS.get(current, frozenset())

    @staticmethod
    def transition(current: ConversationStatus, target: ConversationStatus) -> ConversationStatus:
        """Validate a transition and return the target status."""
        if not ConversationStateMachine.can_transition(current, target):
            raise InvalidTransition(current, target)
        return target
