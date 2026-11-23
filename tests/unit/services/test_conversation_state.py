"""Conversation status state machine (D14)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.domain.conversation import (
    ConversationStateMachine,
    InvalidTransition,
)
from clinic_whatsapp_agent.domain.models import ConversationStatus


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ConversationStatus.BOT, ConversationStatus.HUMAN),
        (ConversationStatus.BOT, ConversationStatus.PENDING_APPROVAL),
        (ConversationStatus.BOT, ConversationStatus.LOCKED),
        (ConversationStatus.BOT, ConversationStatus.CLOSED),
        (ConversationStatus.PENDING_APPROVAL, ConversationStatus.BOT),
        (ConversationStatus.PENDING_APPROVAL, ConversationStatus.HUMAN),
        (ConversationStatus.HUMAN, ConversationStatus.BOT),
        (ConversationStatus.HUMAN, ConversationStatus.CLOSED),
        (ConversationStatus.LOCKED, ConversationStatus.BOT),
        (ConversationStatus.CLOSED, ConversationStatus.BOT),
    ],
)
def test_valid_transitions(current: ConversationStatus, target: ConversationStatus) -> None:
    assert ConversationStateMachine.transition(current, target) is target


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ConversationStatus.HUMAN, ConversationStatus.PENDING_APPROVAL),
        (ConversationStatus.LOCKED, ConversationStatus.PENDING_APPROVAL),
        (ConversationStatus.CLOSED, ConversationStatus.HUMAN),
        (ConversationStatus.CLOSED, ConversationStatus.PENDING_APPROVAL),
    ],
)
def test_invalid_transitions_raise(current: ConversationStatus, target: ConversationStatus) -> None:
    assert ConversationStateMachine.can_transition(current, target) is False
    with pytest.raises(InvalidTransition):
        ConversationStateMachine.transition(current, target)
