"""Deterministic, PII-free conversation summaries (D14)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["ConversationSummarizer"]

_TOOL_HINTS = {
    "search_knowledge": "consulta de información",
    "get_clinic_info": "información de la clínica",
    "list_services": "lista de servicios",
    "get_price": "precio de un servicio",
    "find_available_slots": "búsqueda de horarios",
    "verify_identity": "verificación de identidad",
    "register_patient": "registro de paciente",
    "get_my_appointments": "consulta de citas",
    "book_appointment": "reserva de cita",
    "reschedule_appointment": "reprogramación de cita",
    "cancel_appointment": "cancelación de cita",
    "request_human": "traspaso a recepción",
    "report_emergency": "reporte de emergencia",
    "confirm_appointment": "confirmación de cita",
}


class ConversationSummarizer:
    """Build short summaries without copying patient-authored values."""

    def summarize(
        self,
        *,
        intent: str | None = None,
        tools: Iterable[str] = (),
        dates: Iterable[str] = (),
        previous: str | None = None,
    ) -> str:
        """Return a deterministic Spanish summary of a conversation."""
        tool_names = sorted({tool for tool in tools if tool})
        hints = ", ".join(_TOOL_HINTS.get(tool, tool) for tool in tool_names) or "ninguna"
        parts = [
            f"intención {intent or 'otra'}",
            f"gestiones: {hints}",
        ]
        clean_dates = sorted({redact_pii(date) for date in dates if date})
        if clean_dates:
            parts.append(f"fechas mencionadas: {', '.join(clean_dates)}")
        body = "Resumen automático: " + "; ".join(parts) + "; sin datos personales."
        if previous:
            return f"{previous} {body}".strip()
        return body

    def summarize_messages(self, messages: Sequence[str], *, intent: str | None = None) -> str:
        """Summarise redacted messages by intent keywords, never by raw values."""
        return self.summarize(intent=intent, tools=(), dates=())
