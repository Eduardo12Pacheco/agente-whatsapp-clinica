"""Human handoff tickets (S11/S17).

T8 creates the tickets deterministically; T9 adds the LLM-written summary,
takeover/return and operator replies.
"""

from __future__ import annotations

import random
from datetime import datetime

from clinic_whatsapp_agent.application.dto import Ticket
from clinic_whatsapp_agent.application.ports import TicketRepository
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["HandoffService"]

_ID_RNG = random.Random(20261122)  # noqa: S311 - deterministic ids, not secrets


class HandoffService:
    """Create one ticket per handoff trigger."""

    def __init__(self, tickets: TicketRepository) -> None:
        self._tickets = tickets

    async def create_ticket(
        self,
        *,
        conversation_id: str,
        reason: str,
        now: datetime,
        priority: str = "normal",
        summary: str | None = None,
    ) -> Ticket:
        """Persist and return a new handoff ticket."""
        ticket = Ticket(
            id=new_id("tkt", now, _ID_RNG),
            conversation_id=conversation_id,
            reason=reason,
            priority=priority,
            summary=summary
            or f"Traspaso a recepción ({reason}). Revise la conversación para continuar.",
            status="open",
            created_at=now,
        )
        return await self._tickets.create(ticket)
