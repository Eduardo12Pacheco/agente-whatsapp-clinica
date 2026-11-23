"""Built-in simulator channel used by the UI route, the API and the CLI (S38)."""

from __future__ import annotations

import random
from datetime import UTC, datetime

from clinic_whatsapp_agent.application.dto import (
    ChannelCapabilities,
    ChannelStatus,
    OutboundMessage,
    SendResult,
)
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.text import digits_only

__all__ = ["SimulatorChannel", "chat_id_for_phone"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets


def chat_id_for_phone(phone: str) -> str:
    """Return the stable simulator chat id for a phone number (D19)."""
    return f"sim:{digits_only(phone)}"


class SimulatorChannel:
    """In-memory channel that records every delivered outbound message."""

    name = "simulator"
    inline_delivery = True
    capabilities = ChannelCapabilities(
        quick_reply_buttons=True,
        typing_indicator=True,
        max_text=4096,
        template_messages=False,
    )

    def __init__(self) -> None:
        self.started = False
        self.sent: list[OutboundMessage] = []
        self._sent_keys: set[str] = set()

    async def start(self) -> None:
        """Mark the channel ready (no external process is needed)."""
        self.started = True

    async def stop(self) -> None:
        """Mark the channel stopped."""
        self.started = False

    async def status(self) -> ChannelStatus:
        """Return the simulator connection state."""
        return ChannelStatus(
            name=self.name,
            state="ready" if self.started else "stopped",
            detail="built-in simulator",
        )

    async def send(self, msg: OutboundMessage) -> SendResult:
        """Record the message; idempotent on the outbox key."""
        if msg.idempotency_key and msg.idempotency_key in self._sent_keys:
            return SendResult(ok=True, external_id=msg.idempotency_key, detail="duplicate")
        self._sent_keys.add(msg.idempotency_key)
        self.sent.append(msg)
        return SendResult(
            ok=True,
            external_id=new_id("sim", datetime.now(UTC), _ID_RNG),
            detail="delivered",
        )

    def clear(self) -> None:
        """Forget delivered messages (tests and the simulator reset route)."""
        self.sent.clear()
        self._sent_keys.clear()
