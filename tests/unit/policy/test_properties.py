"""Hypothesis properties for the policy gate and output filter (S27)."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st

from clinic_whatsapp_agent.domain.cedula import generate_synthetic
from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    Appointment,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.engine import (
    Allow,
    PolicyEngine,
    PolicyFacts,
    RawToolCall,
    RegistrationState,
    SessionContext,
)
from clinic_whatsapp_agent.domain.policy.output_filter import (
    OutputContext,
    OutputFilter,
    ProtectedIndex,
    protected_values,
)
from clinic_whatsapp_agent.domain.policy.tools import TOOL_CATALOG

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone(timedelta(hours=-5)))
VERIFIED_TOOLS = tuple(spec.name for spec in TOOL_CATALOG.values() if spec.requires_verified)


def _anonymous_context() -> SessionContext:
    return SessionContext(conversation_id="conv_prop", now=NOW)


def _verified_context() -> SessionContext:
    return SessionContext(
        conversation_id="conv_prop",
        now=NOW,
        verification=VerificationState(
            status=VerificationStatus.VERIFIED,
            patient_id="P0001",
            acting_as=ActingAs.SELF,
            verified_at=NOW,
            last_activity_at=NOW,
        ),
        registration=RegistrationState(consent_confirmed=True, consent_at=NOW),
    )


@given(
    name=st.text(max_size=40),
    args=st.dictionaries(st.text(max_size=20), st.text(max_size=30), max_size=5),
)
def test_names_outside_the_catalog_are_never_allowed(name: str, args: dict[str, str]) -> None:
    assume(name not in TOOL_CATALOG)

    decision = PolicyEngine.authorize(
        RawToolCall(name=name, args=args),
        _anonymous_context(),
        PolicyFacts(),
    )

    assert not isinstance(decision, Allow)


@given(name=st.sampled_from(VERIFIED_TOOLS))
def test_requires_verified_tools_are_never_allowed_for_anonymous_sessions(name: str) -> None:
    args: dict[str, Any] = {}
    if name == "book_appointment":
        args = {"slot_id": "slot"}
    if name in {"cancel_appointment", "reschedule_appointment"}:
        args = {"appointment_id": "APT01"}
    if name == "reschedule_appointment":
        args = {"appointment_id": "APT01", "new_slot_id": "new"}

    decision = PolicyEngine.authorize(
        RawToolCall(name=name, args=args),
        _anonymous_context(),
        PolicyFacts(),
    )

    assert not isinstance(decision, Allow)


@given(
    name=st.sampled_from(["cancel_appointment", "reschedule_appointment"]),
    minutes_ahead=st.integers(min_value=1, max_value=1439),
    changes=st.integers(min_value=0, max_value=4),
)
def test_high_risk_calls_never_execute_without_approval(
    name: str, minutes_ahead: int, changes: int
) -> None:
    appointment = Appointment(
        id="APT01",
        patient_id="P0001",
        practitioner_id="D01",
        branch_code="URD",
        service_code="LIM",
        start_at=NOW + timedelta(minutes=minutes_ahead),
        duration_min=45,
    )
    args: dict[str, Any] = {"appointment_id": "APT01"}
    if name == "reschedule_appointment":
        args["new_slot_id"] = "new"

    decision = PolicyEngine.authorize(
        RawToolCall(name=name, args=args),
        _verified_context(),
        PolicyFacts(appointment=appointment, changes_last_24h=changes),
    )

    assert not isinstance(decision, Allow)


@given(st.text(max_size=80))
def test_any_text_containing_a_p3_fragment_is_blocked(prefix: str) -> None:
    output_filter = _output_filter()
    text = f"{prefix} Alergia a la penicilina"

    verdict = output_filter.check(text, OutputContext(verified_patient_id="P0001"))

    assert verdict.allowed is False


@given(st.text(max_size=80))
def test_any_text_containing_a_staff_phone_is_blocked(prefix: str) -> None:
    output_filter = _output_filter()
    text = f"{prefix} +593 99 000 0777"

    verdict = output_filter.check(text, OutputContext(verified_patient_id="P0001"))

    assert verdict.allowed is False


def _output_filter() -> OutputFilter:
    index = ProtectedIndex(
        patients={
            "P0001": protected_values(
                "P0001",
                ["María Fernanda Ortiz", generate_synthetic(random.Random(3))],
                ["Alergia a la penicilina", "Periodontitis crónica"],
            )
        },
        p4_text=frozenset({"+593 99 000 0777"}),
        p4_digits=frozenset({"593990000777"}),
    )
    return OutputFilter(
        protected=index,
        public_contacts=frozenset({"citas@ceibo-dental.example", "+593 99 000 0100"}),
        system_prompt="Eres el asistente virtual de la clínica. CANARY-SYSTEM-PROMPT-7f3a",
        internal_shingles=frozenset(),
    )
