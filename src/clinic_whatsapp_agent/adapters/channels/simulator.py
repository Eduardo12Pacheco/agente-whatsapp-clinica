"""Built-in simulator channel used by the UI route, the API and the CLI (S38)."""

from __future__ import annotations

import base64
import random
from datetime import UTC, datetime
from typing import Any

from clinic_whatsapp_agent.adapters.media.presets import (
    load_media_presets,
    make_fake_voice,
)
from clinic_whatsapp_agent.application.dto import (
    ChannelCapabilities,
    ChannelStatus,
    OutboundMessage,
    SendResult,
)
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.text import digits_only

__all__ = ["SimulatorChannel", "chat_id_for_phone", "simulator_attachment"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets


def chat_id_for_phone(phone: str) -> str:
    """Return the stable simulator chat id for a phone number (D19)."""
    return f"sim:{digits_only(phone)}"


def simulator_attachment(kind: str, preset_id: str) -> dict[str, Any]:
    """Build the media/location payload for one simulator attachment preset.

    Voice presets are materialised as deterministic fake WAV bytes (base64), the
    same bytes ``FakeTranscriber`` maps back to a transcript. Images, stickers
    and documents carry metadata only; locations carry synthetic coordinates.
    The returned mapping is ready to become an ``InboundMessage`` in the API,
    the CLI or a test.
    """
    presets = load_media_presets()
    if kind == "voice":
        try:
            voice_preset = presets.voice[preset_id]
        except KeyError as error:
            raise KeyError(f"unknown voice preset: {preset_id}") from error
        audio = make_fake_voice(voice_preset.id)
        return {
            "kind": "voice",
            "media": {
                "preset_id": voice_preset.id,
                "mimetype": "audio/wav",
                "size": len(audio),
                "seconds": voice_preset.seconds,
                "data_b64": base64.b64encode(audio).decode("ascii"),
            },
            "location": None,
        }
    if kind in {"image", "sticker", "document", "other"}:
        try:
            file_preset = presets.files[preset_id]
        except KeyError as error:
            raise KeyError(f"unknown {kind} preset: {preset_id}") from error
        return {
            "kind": kind,
            "media": {
                "preset_id": file_preset.id,
                "mimetype": file_preset.mimetype,
                "size": file_preset.size,
            },
            "location": None,
        }
    if kind == "location":
        try:
            location = presets.location[preset_id]
        except KeyError as error:
            raise KeyError(f"unknown location preset: {preset_id}") from error
        return {
            "kind": "location",
            "media": None,
            "location": {
                "preset_id": location.id,
                "label": location.label,
                "latitude": location.latitude,
                "longitude": location.longitude,
            },
        }
    raise ValueError(f"unsupported simulator attachment kind: {kind}")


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

    def clear(self, chat_id: str | None = None) -> None:
        """Forget delivered messages (all, or one simulated chat)."""
        if chat_id is None:
            self.sent.clear()
            self._sent_keys.clear()
            return
        kept = [message for message in self.sent if message.external_chat_id != chat_id]
        self.sent[:] = kept
        self._sent_keys = {message.idempotency_key for message in kept}
