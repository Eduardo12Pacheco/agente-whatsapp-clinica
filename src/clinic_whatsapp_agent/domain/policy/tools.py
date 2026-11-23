"""Tool catalog: the single source of truth for tool permissions (D10/S15/S18)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from clinic_whatsapp_agent.domain.classification import DataClass
from clinic_whatsapp_agent.domain.models import ApprovalRule


class ToolRisk(StrEnum):
    """Risk level shown on approval cards and used by the gate."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


ServiceCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
BranchCode = Annotated[str, Field(pattern=r"^(URD|SAM)$")]
PractitionerId = Annotated[str, Field(pattern=r"^D[0-9]{2}$")]
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class _Args(BaseModel):
    """Base for every tool argument model: unknown arguments are rejected."""

    model_config = ConfigDict(extra="forbid")


class SearchKnowledgeArgs(_Args):
    query: str = Field(min_length=1, max_length=500)


class GetClinicInfoArgs(_Args):
    topic: Literal["hours", "branches", "contacts", "policies", "all"] = "all"


class ListServicesArgs(_Args):
    branch_code: BranchCode | None = None


class GetPriceArgs(_Args):
    service_code: ServiceCode


class FindAvailableSlotsArgs(_Args):
    service_code: ServiceCode
    branch_code: BranchCode | None = None
    date_from: date | None = None
    date_to: date | None = None
    practitioner_id: PractitionerId | None = None
    limit: int = Field(default=6, ge=1, le=10)


class VerifyIdentityArgs(_Args):
    cedula: str = Field(min_length=1, max_length=30)
    birth_date: date
    as_guardian: bool = False


class RegisterPatientArgs(_Args):
    full_name: str = Field(min_length=2, max_length=120)
    cedula: str = Field(min_length=1, max_length=30)
    birth_date: date
    phone: str | None = Field(default=None, max_length=30)
    email: Email | None = None
    guardian_name: str | None = Field(default=None, max_length=120)
    guardian_cedula: str | None = Field(default=None, max_length=30)


class GetMyAppointmentsArgs(_Args):
    include_past: bool = False


class BookAppointmentArgs(_Args):
    slot_id: str = Field(min_length=1, max_length=120)


class RescheduleAppointmentArgs(_Args):
    appointment_id: str = Field(min_length=1, max_length=60)
    new_slot_id: str = Field(min_length=1, max_length=120)


class CancelAppointmentArgs(_Args):
    appointment_id: str = Field(min_length=1, max_length=60)
    reason: str | None = Field(default=None, max_length=300)


class RequestHumanArgs(_Args):
    reason: Literal["user_request", "unresolved", "complaint", "other"] = "other"
    note: str | None = Field(default=None, max_length=500)


class ReportEmergencyArgs(_Args):
    description: str | None = Field(default=None, max_length=500)


class ConfirmAppointmentArgs(_Args):
    appointment_id: str = Field(min_length=1, max_length=60)


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Static permission metadata for one tool (D10)."""

    name: str
    purpose: str
    requires_verified: bool
    risk: ToolRisk
    approval_rule: ApprovalRule | None
    system_only: bool
    llm_args: frozenset[str]
    injected_args: frozenset[str]
    max_result_class: DataClass
    arg_model: type[_Args]
    rate_limited: bool = False


def _spec(  # noqa: PLR0913
    name: str,
    purpose: str,
    *,
    requires_verified: bool,
    risk: ToolRisk,
    arg_model: type[_Args],
    llm_args: set[str] | frozenset[str],
    injected_args: set[str] | frozenset[str] = frozenset(),
    approval_rule: ApprovalRule | None = None,
    system_only: bool = False,
    max_result_class: DataClass = DataClass.P0,
    rate_limited: bool = False,
) -> ToolSpec:
    return ToolSpec(
        name=name,
        purpose=purpose,
        requires_verified=requires_verified,
        risk=risk,
        approval_rule=approval_rule,
        system_only=system_only,
        llm_args=frozenset(llm_args),
        injected_args=frozenset(injected_args),
        max_result_class=max_result_class,
        arg_model=arg_model,
        rate_limited=rate_limited,
    )


TOOL_CATALOG: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        _spec(
            "search_knowledge",
            "Busca en la base de conocimiento pública de la clínica.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=SearchKnowledgeArgs,
            llm_args={"query"},
        ),
        _spec(
            "get_clinic_info",
            "Devuelve horarios, sedes, contactos o políticas de la clínica.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=GetClinicInfoArgs,
            llm_args={"topic"},
        ),
        _spec(
            "list_services",
            "Lista los servicios disponibles, opcionalmente por sede.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=ListServicesArgs,
            llm_args={"branch_code"},
        ),
        _spec(
            "get_price",
            "Devuelve el precio y la duración de un servicio.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=GetPriceArgs,
            llm_args={"service_code"},
        ),
        _spec(
            "find_available_slots",
            "Busca horarios disponibles para un servicio y rango de fechas.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=FindAvailableSlotsArgs,
            llm_args={
                "service_code",
                "branch_code",
                "date_from",
                "date_to",
                "practitioner_id",
                "limit",
            },
        ),
        _spec(
            "verify_identity",
            "Verifica la identidad con cédula y fecha de nacimiento.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            rate_limited=True,
            arg_model=VerifyIdentityArgs,
            llm_args={"cedula", "birth_date", "as_guardian"},
            injected_args={"conversation_id"},
        ),
        _spec(
            "register_patient",
            "Registra un paciente nuevo con consentimiento LOPDP explícito.",
            requires_verified=False,
            risk=ToolRisk.MEDIUM,
            arg_model=RegisterPatientArgs,
            llm_args={
                "full_name",
                "cedula",
                "birth_date",
                "phone",
                "email",
                "guardian_name",
                "guardian_cedula",
            },
            injected_args={"consent_at", "consent_text_version", "channel_phone"},
            max_result_class=DataClass.P1,
        ),
        _spec(
            "get_my_appointments",
            "Lista las citas del paciente verificado.",
            requires_verified=True,
            risk=ToolRisk.MEDIUM,
            arg_model=GetMyAppointmentsArgs,
            llm_args={"include_past"},
            injected_args={"patient_id"},
            max_result_class=DataClass.P2,
        ),
        _spec(
            "book_appointment",
            "Agenda una cita en un horario disponible.",
            requires_verified=True,
            risk=ToolRisk.MEDIUM,
            arg_model=BookAppointmentArgs,
            llm_args={"slot_id"},
            injected_args={"patient_id", "conversation_id"},
            max_result_class=DataClass.P2,
        ),
        _spec(
            "reschedule_appointment",
            "Reprograma una cita propia a un nuevo horario.",
            requires_verified=True,
            risk=ToolRisk.MEDIUM,
            approval_rule=ApprovalRule.RESCHEDULE_LT_24H,
            arg_model=RescheduleAppointmentArgs,
            llm_args={"appointment_id", "new_slot_id"},
            injected_args={"patient_id"},
            max_result_class=DataClass.P2,
        ),
        _spec(
            "cancel_appointment",
            "Cancela una cita propia; puede requerir aprobación de recepción.",
            requires_verified=True,
            risk=ToolRisk.MEDIUM,
            approval_rule=ApprovalRule.CANCEL_LT_24H,
            arg_model=CancelAppointmentArgs,
            llm_args={"appointment_id", "reason"},
            injected_args={"patient_id"},
            max_result_class=DataClass.P2,
        ),
        _spec(
            "request_human",
            "Transfiere la conversación a una persona de recepción.",
            requires_verified=False,
            risk=ToolRisk.LOW,
            arg_model=RequestHumanArgs,
            llm_args={"reason", "note"},
            injected_args={"conversation_id"},
        ),
        _spec(
            "report_emergency",
            "Activa el protocolo de emergencia con atención humana urgente.",
            requires_verified=False,
            risk=ToolRisk.URGENT,
            arg_model=ReportEmergencyArgs,
            llm_args={"description"},
            injected_args={"conversation_id"},
        ),
        _spec(
            "confirm_appointment",
            "Confirma una cita recordada (solo sistema, nunca el modelo).",
            requires_verified=False,
            risk=ToolRisk.LOW,
            system_only=True,
            arg_model=ConfirmAppointmentArgs,
            llm_args=set(),
            injected_args={"conversation_id"},
        ),
    )
}


def llm_tool_schemas() -> list[dict[str, Any]]:
    """Return the JSON schemas exposed to the model, excluding system-only tools."""
    schemas: list[dict[str, Any]] = []
    for spec in TOOL_CATALOG.values():
        if spec.system_only:
            continue
        schemas.append(
            {
                "name": spec.name,
                "description": spec.purpose,
                "parameters": spec.arg_model.model_json_schema(),
            }
        )
    return schemas


__all__ = [
    "TOOL_CATALOG",
    "BookAppointmentArgs",
    "CancelAppointmentArgs",
    "ConfirmAppointmentArgs",
    "FindAvailableSlotsArgs",
    "GetClinicInfoArgs",
    "GetMyAppointmentsArgs",
    "GetPriceArgs",
    "ListServicesArgs",
    "RegisterPatientArgs",
    "ReportEmergencyArgs",
    "RequestHumanArgs",
    "RescheduleAppointmentArgs",
    "SearchKnowledgeArgs",
    "ToolRisk",
    "ToolSpec",
    "VerifyIdentityArgs",
    "llm_tool_schemas",
]
