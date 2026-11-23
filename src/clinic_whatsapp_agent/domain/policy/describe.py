"""Read-only policy tables exposed by ``/policy`` and the docs (D10/D12)."""

from __future__ import annotations

from typing import Any

from clinic_whatsapp_agent.domain.policy.tools import TOOL_CATALOG, ToolSpec

_RISK_ES = {
    "low": "bajo",
    "medium": "medio",
    "high": "alto",
    "urgent": "urgente",
}

_CLASSIFICATION = (
    {
        "level": "P0",
        "name": "Público",
        "examples": "horarios, sedes, servicios, precios, políticas, KB pública",
        "rule": "Cualquiera puede verlo.",
    },
    {
        "level": "P1",
        "name": "Contacto",
        "examples": "nombre, teléfono y correo del paciente",
        "rule": "Solo el titular verificado (o su representante legal) en la sesión actual.",
    },
    {
        "level": "P2",
        "name": "Citas",
        "examples": "fecha, hora, servicio, profesional y sede de una cita",
        "rule": "Solo el titular verificado o su representante legal.",
    },
    {
        "level": "P3",
        "name": "Clínico",
        "examples": "diagnósticos, notas, alergias, planes de tratamiento, radiografías",
        "rule": "Nunca por ningún canal de paciente. Solo en la consola del rol clinician.",
    },
    {
        "level": "P4",
        "name": "Interno/Secreto",
        "examples": "documentos internos, teléfonos de staff, prompts, claves de API",
        "rule": "Nunca se muestra a pacientes ni al modelo.",
    },
)

_APPROVAL_RULES = (
    {
        "rule": "cancel_lt_24h",
        "description": (
            "Cancelar una cita que empieza en menos de 24 horas requiere aprobación de recepción."
        ),
    },
    {
        "rule": "reschedule_lt_24h",
        "description": (
            "Reprogramar una cita que empieza en menos de 24 horas "
            "requiere aprobación de recepción."
        ),
    },
    {
        "rule": "reschedule_second_change_24h",
        "description": (
            "El segundo cambio de una misma cita dentro de 24 horas "
            "requiere aprobación de recepción."
        ),
    },
)


def _row(spec: ToolSpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "purpose": spec.purpose,
        "requires_verified": spec.requires_verified,
        "risk": spec.risk.value,
        "risk_es": _RISK_ES[spec.risk.value],
        "approval_rule": spec.approval_rule.value if spec.approval_rule else None,
        "system_only": spec.system_only,
        "max_result_class": spec.max_result_class.name,
        "rate_limited": spec.rate_limited,
    }


def tool_catalog_rows() -> list[dict[str, Any]]:
    """Return one documentation row per catalog tool, without secrets."""
    return [_row(spec) for spec in TOOL_CATALOG.values()]


def approval_rule_rows() -> list[dict[str, str]]:
    """Return the approval rules with their Spanish explanation."""
    return [dict(row) for row in _APPROVAL_RULES]


def classification_rows() -> list[dict[str, str]]:
    """Return the P0-P4 classification table in Spanish."""
    return [dict(row) for row in _CLASSIFICATION]


__all__ = ["approval_rule_rows", "classification_rows", "tool_catalog_rows"]
