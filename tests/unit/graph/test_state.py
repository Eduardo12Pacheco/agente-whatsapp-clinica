"""Graph state schema and JSON-primitive serialisation helpers (D4/S13)."""

from __future__ import annotations

from datetime import UTC, datetime

from clinic_whatsapp_agent.application.graph.state import (
    ConversationState,
    registration_to_dict,
    verification_from_dict,
    verification_to_dict,
)
from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    VerificationState,
    VerificationStatus,
)


def test_conversation_state_declares_the_planned_fields() -> None:
    expected = {
        "messages",
        "summary",
        "verification",
        "registration",
        "risk_score",
        "unresolved_streak",
        "notice_sent",
        "pending_intent",
        "open_reminder_id",
        "scenario_id",
        "conversation_id",
        "channel",
        "chat_phone",
        "turn_id",
        "now_iso",
        "user_text",
        "input_source",
        "input_kind",
        "quick_reply_action",
        "guardrail",
        "forced_tool_calls",
        "approval",
        "iterations",
        "retrieval",
        "intent",
        "reply",
        "quick_replies",
        "handoff",
        "events",
    }
    assert expected <= set(ConversationState.__annotations__)


def test_verification_round_trips_through_plain_json_values() -> None:
    now = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    state = VerificationState(
        status=VerificationStatus.VERIFIED,
        patient_id="P0002",
        acting_as=ActingAs.SELF,
        verified_at=now,
        last_activity_at=now,
        failed_attempts=1,
    )
    payload = verification_to_dict(state)
    assert isinstance(payload["verified_at"], str)
    restored = verification_from_dict(payload)
    assert restored == state


def test_verification_from_empty_or_partial_dict_is_anonymous() -> None:
    restored = verification_from_dict({})
    assert restored.status is VerificationStatus.ANONYMOUS
    assert restored.patient_id is None
    assert verification_from_dict({"status": "verified"}).status is VerificationStatus.VERIFIED


def test_registration_serialises_datetimes_as_iso_strings() -> None:
    payload = registration_to_dict(
        {
            "consent_prompted": True,
            "consent_confirmed": True,
            "consent_at": datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
            "consent_text_version": "1.0",
            "draft": {"full_name": "Andrea"},
        }
    )
    assert payload["consent_at"] == "2026-12-01T14:00:00+00:00"
    assert payload["draft"] == {"full_name": "Andrea"}
    assert payload["consent_text_version"] == "1.0"
