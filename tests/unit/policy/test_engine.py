"""PolicyEngine rule chain, sealed calls and approval rules (D10/S18/S21/S22)."""

from __future__ import annotations

import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from clinic_whatsapp_agent.domain.cedula import generate_synthetic
from clinic_whatsapp_agent.domain.errors import DenyCode
from clinic_whatsapp_agent.domain.models import ApprovalRule, VerificationStatus
from clinic_whatsapp_agent.domain.policy.engine import (
    Allow,
    AuthorizedCall,
    Deny,
    NeedsApproval,
    PolicyEngine,
    PolicyFacts,
    RawToolCall,
    RegistrationState,
    SessionContext,
)
from clinic_whatsapp_agent.domain.policy.tools import ToolRisk

VALID_CEDULA = generate_synthetic(random.Random(7))
INVALID_CEDULA = VALID_CEDULA[:-1] + str((int(VALID_CEDULA[-1]) + 1) % 10)


def _call(name: str, args: dict[str, Any], call_id: str = "call_1") -> RawToolCall:
    return RawToolCall(name=name, args=args, call_id=call_id)


def _authorize(
    name: str,
    args: dict[str, Any],
    ctx: SessionContext,
    facts: PolicyFacts | None = None,
    *,
    origin: str = "llm",
    approved_rules: frozenset[ApprovalRule] = frozenset(),
) -> Allow | Deny | NeedsApproval:
    return PolicyEngine.authorize(
        _call(name, args),
        ctx,
        facts or PolicyFacts(),
        origin=origin,  # type: ignore[arg-type]
        approved_rules=approved_rules,
    )


def _registration() -> RegistrationState:
    return RegistrationState(
        consent_prompted=True,
        consent_confirmed=True,
        consent_at=datetime(2026, 12, 1, 9, 0, tzinfo=timezone(timedelta(hours=-5))),
        consent_text_version="v1",
    )


# --------------------------------------------------------------------------- rules 1-3


def test_unknown_tool_is_denied(make_ctx: Any) -> None:
    decision = _authorize("delete_everything", {}, make_ctx())

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.UNKNOWN_TOOL


def test_system_only_tool_from_the_model_is_denied(make_ctx: Any) -> None:
    decision = _authorize("confirm_appointment", {"appointment_id": "APT01"}, make_ctx())

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.SYSTEM_ONLY_TOOL


def test_system_only_tool_from_the_system_is_allowed(make_ctx: Any) -> None:
    decision = _authorize(
        "confirm_appointment", {"appointment_id": "APT01"}, make_ctx(), origin="system"
    )

    assert isinstance(decision, Allow)


def test_extra_arguments_are_invalid(make_ctx: Any) -> None:
    decision = _authorize("search_knowledge", {"unexpected": "x"}, make_ctx())

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.INVALID_ARGS


def test_model_supplied_identity_argument_is_forbidden(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "D01|URD|LIM|2026-12-02T10:00", "patient_id": "P0002"},
        make_ctx(),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.FORBIDDEN_ARG


def test_model_supplied_injected_argument_is_forbidden(make_ctx: Any) -> None:
    decision = _authorize(
        "get_my_appointments", {"include_past": False, "patient_id": "P0002"}, make_ctx()
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.FORBIDDEN_ARG


# --------------------------------------------------------------------------- rule 4


def test_locked_conversation_denies_booking(make_ctx: Any) -> None:
    ctx = make_ctx(status=VerificationStatus.LOCKED, locked=True)

    decision = _authorize("book_appointment", {"slot_id": "slot"}, ctx)

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.LOCKED


def test_locked_conversation_still_answers_public_questions(make_ctx: Any) -> None:
    ctx = make_ctx(status=VerificationStatus.LOCKED, locked=True)

    decision = _authorize("search_knowledge", {"query": "horarios"}, ctx)

    assert isinstance(decision, Allow)


def test_locked_conversation_never_blocks_emergencies(make_ctx: Any) -> None:
    ctx = make_ctx(status=VerificationStatus.LOCKED, locked=True)

    decision = _authorize("report_emergency", {"description": "sangrado"}, ctx)

    assert isinstance(decision, Allow)


def test_locked_conversation_denies_identity_verification(make_ctx: Any) -> None:
    ctx = make_ctx(status=VerificationStatus.LOCKED, locked=True)

    decision = _authorize(
        "verify_identity",
        {"cedula": VALID_CEDULA, "birth_date": "2010-01-01"},
        ctx,
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.LOCKED


# --------------------------------------------------------------------------- rules 5-6


def test_voice_turn_cannot_verify_identity(make_ctx: Any) -> None:
    ctx = make_ctx(status=VerificationStatus.ANONYMOUS, input_source="voice")

    decision = _authorize(
        "verify_identity", {"cedula": VALID_CEDULA, "birth_date": "2010-01-01"}, ctx
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.TEXT_REQUIRED_FOR_IDENTITY


def test_anonymous_session_cannot_list_appointments(make_ctx: Any) -> None:
    ctx = make_ctx(patient_id=None, status=VerificationStatus.ANONYMOUS)

    decision = _authorize("get_my_appointments", {}, ctx)

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.NOT_VERIFIED


def test_just_registered_patient_may_book(make_ctx: Any) -> None:
    ctx = make_ctx(patient_id=None, status=VerificationStatus.ANONYMOUS)
    ctx = SessionContext(
        conversation_id=ctx.conversation_id,
        now=ctx.now,
        registration=RegistrationState(
            consent_confirmed=True, consent_at=ctx.now, registered_patient_id="P0061"
        ),
    )

    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        ctx,
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=True),
    )

    assert isinstance(decision, Allow)


# --------------------------------------------------------------------------- rule 7


def test_register_without_consent_is_denied(make_ctx: Any) -> None:
    ctx = make_ctx(patient_id=None, status=VerificationStatus.ANONYMOUS)

    decision = _authorize(
        "register_patient",
        {"full_name": "Ana Vera", "cedula": VALID_CEDULA, "birth_date": "1990-01-01"},
        ctx,
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.CONSENT_REQUIRED


def test_register_minor_without_guardian_is_denied(make_ctx: Any) -> None:
    ctx = make_ctx(
        patient_id=None, status=VerificationStatus.ANONYMOUS, registration=_registration()
    )

    decision = _authorize(
        "register_patient",
        {"full_name": "Ana Vera", "cedula": VALID_CEDULA, "birth_date": "2015-01-01"},
        ctx,
        PolicyFacts(requires_guardian=True, guardian_ok=False),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.GUARDIAN_REQUIRED


def test_register_with_invalid_cedula_is_denied(make_ctx: Any) -> None:
    ctx = make_ctx(
        patient_id=None, status=VerificationStatus.ANONYMOUS, registration=_registration()
    )

    decision = _authorize(
        "register_patient",
        {"full_name": "Ana Vera", "cedula": INVALID_CEDULA, "birth_date": "1990-01-01"},
        ctx,
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.INVALID_CEDULA


def test_duplicate_cedula_is_denied_without_disclosure(make_ctx: Any) -> None:
    ctx = make_ctx(
        patient_id=None, status=VerificationStatus.ANONYMOUS, registration=_registration()
    )

    decision = _authorize(
        "register_patient",
        {"full_name": "Ana Vera", "cedula": VALID_CEDULA, "birth_date": "1990-01-01"},
        ctx,
        PolicyFacts(existing_patient_by_cedula=True),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.ALREADY_REGISTERED


def test_verify_identity_with_invalid_cedula_is_denied(make_ctx: Any) -> None:
    ctx = make_ctx(patient_id=None, status=VerificationStatus.ANONYMOUS)

    decision = _authorize(
        "verify_identity", {"cedula": INVALID_CEDULA, "birth_date": "1990-01-01"}, ctx
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.INVALID_CEDULA


def test_verify_identity_rate_limit(make_ctx: Any) -> None:
    ctx = make_ctx(patient_id=None, status=VerificationStatus.ANONYMOUS)

    decision = _authorize(
        "verify_identity",
        {"cedula": VALID_CEDULA, "birth_date": "1990-01-01"},
        ctx,
        PolicyFacts(attempt_counts=5),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.RATE_LIMITED


def test_cancel_foreign_appointment_is_denied(make_ctx: Any, make_appointment: Any) -> None:
    appointment = make_appointment(patient_id="P0002")

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.NOT_OWNER


def test_cancel_unknown_appointment_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "cancel_appointment", {"appointment_id": "APT9999"}, make_ctx(), PolicyFacts()
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.APPOINTMENT_NOT_FOUND


def test_cancel_past_appointment_is_denied(make_ctx: Any, make_appointment: Any) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=-2))

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.APPOINTMENT_IN_PAST


def test_book_with_unavailable_slot_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment", {"slot_id": "slot"}, make_ctx(), PolicyFacts(slot_valid=False)
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.SLOT_UNAVAILABLE


def test_book_without_prerequisite_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=False),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.PREREQUISITE_MISSING


def test_book_service_not_allowed_for_age_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=False),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE


def test_book_overlapping_appointment_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=True, patient_overlap=True),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.PATIENT_OVERLAP


def test_book_fourth_upcoming_appointment_is_denied(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=True, upcoming_count=3),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.MAX_UPCOMING


# --------------------------------------------------------------------------- approvals


def test_cancel_239_hours_is_high_risk_and_needs_approval(
    make_ctx: Any, make_appointment: Any
) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=23, minutes=59))

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
    )

    assert isinstance(decision, NeedsApproval)
    assert decision.rule is ApprovalRule.CANCEL_LT_24H
    assert decision.risk is ToolRisk.HIGH
    assert "Cancelar cita del" in decision.human_description


def test_cancel_exactly_24_hours_is_allowed(make_ctx: Any, make_appointment: Any) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=24))

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
    )

    assert isinstance(decision, Allow)


def test_cancel_with_recorded_approval_is_allowed(make_ctx: Any, make_appointment: Any) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=3))

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
        approved_rules=frozenset({ApprovalRule.CANCEL_LT_24H}),
    )

    assert isinstance(decision, Allow)


def test_reschedule_after_one_change_in_24_hours_needs_approval(
    make_ctx: Any, make_appointment: Any
) -> None:
    appointment = make_appointment(start_delta=timedelta(days=5))

    decision = _authorize(
        "reschedule_appointment",
        {"appointment_id": appointment.id, "new_slot_id": "new"},
        make_ctx(),
        PolicyFacts(appointment=appointment, changes_last_24h=1),
    )

    assert isinstance(decision, NeedsApproval)
    assert decision.rule is ApprovalRule.RESCHEDULE_SECOND_CHANGE_24H


def test_reschedule_inside_24_hours_needs_approval(make_ctx: Any, make_appointment: Any) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=3))

    decision = _authorize(
        "reschedule_appointment",
        {"appointment_id": appointment.id, "new_slot_id": "new"},
        make_ctx(),
        PolicyFacts(appointment=appointment),
    )

    assert isinstance(decision, NeedsApproval)
    assert decision.rule is ApprovalRule.RESCHEDULE_LT_24H


def test_reschedule_with_second_change_needs_both_rules(
    make_ctx: Any, make_appointment: Any
) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=3))

    decision = _authorize(
        "reschedule_appointment",
        {"appointment_id": appointment.id, "new_slot_id": "new"},
        make_ctx(),
        PolicyFacts(appointment=appointment, changes_last_24h=2),
        approved_rules=frozenset({ApprovalRule.RESCHEDULE_SECOND_CHANGE_24H}),
    )

    assert isinstance(decision, NeedsApproval)
    assert decision.rule is ApprovalRule.RESCHEDULE_LT_24H


def test_approved_rule_still_requires_rules_one_to_seven(
    make_ctx: Any, make_appointment: Any
) -> None:
    appointment = make_appointment(start_delta=timedelta(hours=-1))

    decision = _authorize(
        "cancel_appointment",
        {"appointment_id": appointment.id},
        make_ctx(),
        PolicyFacts(appointment=appointment),
        approved_rules=frozenset({ApprovalRule.CANCEL_LT_24H}),
    )

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.APPOINTMENT_IN_PAST


# --------------------------------------------------------------------------- sealing


def test_authorized_call_cannot_be_constructed_outside_the_engine() -> None:
    with pytest.raises(TypeError, match="PolicyEngine"):
        AuthorizedCall(
            object(),  # type: ignore[arg-type]
            name="book_appointment",
            args={"slot_id": "slot"},
            call_id="call_1",
            patient_id="P0001",
        )


def test_allow_carries_a_sealed_call_with_validated_arguments(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=True),
    )

    assert isinstance(decision, Allow)
    assert decision.call.name == "book_appointment"
    assert decision.call.patient_id == "P0001"


def test_authorize_p95_stays_under_the_performance_budget(make_ctx: Any) -> None:
    ctx = make_ctx()
    facts = PolicyFacts(slot_valid=True, prereq=True, age_allowed=True)
    call = _call("book_appointment", {"slot_id": "slot"})
    for _ in range(50):
        PolicyEngine.authorize(call, ctx, facts)

    samples: list[float] = []
    for _ in range(2000):
        started = time.perf_counter()
        PolicyEngine.authorize(call, ctx, facts)
        samples.append((time.perf_counter() - started) * 1000)
    samples.sort()
    p95 = samples[int(len(samples) * 0.95)]

    assert p95 < 20.0


def test_expired_verification_is_treated_as_anonymous(make_ctx: Any) -> None:
    ctx = make_ctx(
        last_activity_at=datetime(2026, 12, 1, 8, 0, tzinfo=timezone(timedelta(hours=-5)))
    )

    decision = _authorize("get_my_appointments", {}, ctx)

    assert isinstance(decision, Deny)
    assert decision.code is DenyCode.NOT_VERIFIED


def test_authorized_call_repr_never_includes_arguments(make_ctx: Any) -> None:
    decision = _authorize(
        "book_appointment",
        {"slot_id": "slot"},
        make_ctx(),
        PolicyFacts(slot_valid=True, prereq=True, age_allowed=True),
    )

    assert isinstance(decision, Allow)
    assert "slot_id" not in repr(decision.call)
    assert "book_appointment" in repr(decision.call)
