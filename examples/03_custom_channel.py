"""Custom channel example: implement ChannelPort with only the public SDK."""

from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from clinic_whatsapp_agent import ClinicAssistant, OutboundMessage, Settings


@dataclass
class _Result:
    ok: bool = True
    external_id: str | None = None
    detail: str | None = None
    retryable: bool = True


@dataclass
class _Status:
    name: str
    state: str
    detail: str | None = None


class ConsoleChannel:
    """A tiny in-process channel that prints outbound messages."""

    name = "console"
    inline_delivery = True

    @property
    def capabilities(self) -> object:
        return None

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def status(self) -> object:
        return _Status(name=self.name, state="ready")

    async def send(self, msg: OutboundMessage) -> object:
        print(f"[{self.name}] {msg.text}")
        return _Result(external_id=msg.idempotency_key)


async def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(
            home=Path(temp),
            model_provider="fake",
            embed_provider="fake",
            clock="frozen",
        )
        channel = ConsoleChannel()
        async with ClinicAssistant.from_settings(
            settings, channels=[channel], fake_default_script="free"
        ) as assistant:
            await assistant.respond(
                "Hola, quisiera información de la clínica",
                channel=channel.name,
                external_chat_id="console:1",
            )


if __name__ == "__main__":
    asyncio.run(main())
