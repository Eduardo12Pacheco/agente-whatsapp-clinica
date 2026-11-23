"""Human-readable approval descriptions and policy documentation tables (D10/D12)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from clinic_whatsapp_agent.domain.models import Appointment
from clinic_whatsapp_agent.domain.policy.approvals import describe_approval
from clinic_whatsapp_agent.domain.policy.describe import (
    approval_rule_rows,
    classification_rows,
    tool_catalog_rows,
)

GUAYAQUIL = timezone(timedelta(hours=-5))


def _appointment(start: datetime) -> Appointment:
    return Appointment(
        id="APT01",
        patient_id="P0001",
        practitioner_id="D01",
        branch_code="URD",
        service_code="LIM",
        start_at=start,
        duration_min=45,
    )


def test_cancel_description_uses_spanish_month_and_place_order() -> None:
    appointment = _appointment(datetime(2026, 12, 2, 10, 0, tzinfo=GUAYAQUIL))

    description = describe_approval(
        "cancel_appointment",
        appointment,
        service_name="Limpieza dental (profilaxis)",
        practitioner_name="Dra. Valeria Mendoza",
    )

    assert description == (
        "Cancelar cita del 2 dic 10:00 — Limpieza dental (profilaxis) — Dra. Valeria Mendoza"
    )


def test_reschedule_description_uses_the_reschedule_verb() -> None:
    appointment = _appointment(datetime(2027, 1, 9, 8, 15, tzinfo=GUAYAQUIL))

    description = describe_approval(
        "reschedule_appointment",
        appointment,
        service_name="Consulta de valoración",
        practitioner_name="Dr. Andrés Salazar",
    )

    assert description.startswith("Reprogramar cita del 9 ene 08:15")


def test_description_keeps_utc_inputs_in_guayaquil_time() -> None:
    appointment = _appointment(datetime(2026, 12, 2, 15, 0, tzinfo=UTC))

    description = describe_approval(
        "cancel_appointment",
        appointment,
        service_name="Limpieza dental (profilaxis)",
        practitioner_name="Dra. Valeria Mendoza",
    )

    assert "2 dic 10:00" in description


def test_catalog_rows_expose_every_tool_without_secrets() -> None:
    rows = tool_catalog_rows()

    assert len(rows) == len({row["name"] for row in rows}) == 14
    assert {row["name"] for row in rows} >= {"verify_identity", "confirm_appointment"}
    assert all("risk" in row and "requires_verified" in row for row in rows)
    assert all("101" not in str(row) for row in rows)


def test_approval_rule_rows_document_the_three_rules() -> None:
    rows = approval_rule_rows()

    assert {row["rule"] for row in rows} == {
        "cancel_lt_24h",
        "reschedule_lt_24h",
        "reschedule_second_change_24h",
    }
    assert all(row["description"] for row in rows)


def test_classification_rows_cover_p0_to_p4_in_spanish() -> None:
    rows = classification_rows()

    assert [row["level"] for row in rows] == ["P0", "P1", "P2", "P3", "P4"]
    assert rows[3]["name"] == "Clínico"
    assert "Nunca" in rows[3]["rule"]


def test_description_without_an_appointment_still_names_the_action() -> None:
    description = describe_approval(
        "cancel_appointment", None, service_name="", practitioner_name=""
    )

    assert description == "Cancelar una cita — servicio — profesional"
