"""The tool catalog is the single source of truth for tool permissions (D10/S15)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from clinic_whatsapp_agent.domain.classification import DataClass
from clinic_whatsapp_agent.domain.models import ApprovalRule
from clinic_whatsapp_agent.domain.policy.tools import (
    TOOL_CATALOG,
    CancelAppointmentArgs,
    GetClinicInfoArgs,
    ToolRisk,
    llm_tool_schemas,
)

EXPECTED_TOOLS = {
    "search_knowledge",
    "get_clinic_info",
    "list_services",
    "get_price",
    "find_available_slots",
    "verify_identity",
    "register_patient",
    "get_my_appointments",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
    "request_human",
    "report_emergency",
    "confirm_appointment",
}


def test_catalog_has_the_fourteen_tools_of_d10() -> None:
    assert set(TOOL_CATALOG) == EXPECTED_TOOLS


def test_no_tool_can_return_above_p2() -> None:
    for spec in TOOL_CATALOG.values():
        assert spec.max_result_class <= DataClass.P2, spec.name


def test_confirm_appointment_is_system_only_and_never_offered_to_the_model() -> None:
    spec = TOOL_CATALOG["confirm_appointment"]

    assert spec.system_only is True
    assert "confirm_appointment" not in {item["name"] for item in llm_tool_schemas()}


def test_llm_schemas_exclude_injected_and_forbidden_arguments() -> None:
    schemas = {item["name"]: item for item in llm_tool_schemas()}

    assert set(schemas["book_appointment"]["parameters"]["properties"]) == {"slot_id"}
    assert set(schemas["register_patient"]["parameters"]["properties"]) == {
        "full_name",
        "cedula",
        "birth_date",
        "phone",
        "email",
        "guardian_name",
        "guardian_cedula",
    }
    assert "patient_id" not in schemas["cancel_appointment"]["parameters"]["properties"]


def test_injected_arguments_are_declared_outside_the_llm_surface() -> None:
    assert TOOL_CATALOG["book_appointment"].injected_args == frozenset(
        {"patient_id", "conversation_id"}
    )
    assert TOOL_CATALOG["register_patient"].injected_args == frozenset(
        {"consent_at", "consent_text_version", "channel_phone"}
    )


def test_verify_identity_is_rate_limited_and_approval_rules_are_declared() -> None:
    assert TOOL_CATALOG["verify_identity"].rate_limited is True
    assert TOOL_CATALOG["cancel_appointment"].approval_rule is ApprovalRule.CANCEL_LT_24H
    assert TOOL_CATALOG["reschedule_appointment"].approval_rule is not None
    assert TOOL_CATALOG["report_emergency"].risk is ToolRisk.URGENT


def test_argument_models_forbid_extra_fields() -> None:
    with pytest.raises(ValidationError):
        CancelAppointmentArgs(appointment_id="APT01", patient_id="P0002")
    with pytest.raises(ValidationError):
        GetClinicInfoArgs(topic="parking")


def test_get_clinic_info_topics_are_a_closed_set() -> None:
    assert GetClinicInfoArgs(topic="hours").topic == "hours"
    assert GetClinicInfoArgs(topic="all").topic == "all"
