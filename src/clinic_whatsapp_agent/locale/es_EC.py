"""Spanish (Ecuador) user-facing strings (D36).

Every Spanish literal that reaches a patient or operator lives here; the rest of
``src/`` keeps English code and identifiers. T6 introduces the demo-model strings;
later tasks extend :class:`Msg` with the full conversation copy.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["MSG", "Msg"]


@dataclass(frozen=True, slots=True)
class Msg:
    """Centralised Spanish copy for the WhatsApp assistant."""

    demo_mode: str = (
        "Modo demostración (modelo simulado): pruebe los escenarios guionados "
        "o configure Ollama en Ajustes."
    )
    summary: str = (
        "Resumen de la conversación: el paciente consultó por los servicios de la clínica."
    )


MSG = Msg()
