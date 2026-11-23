"""Full application harness: real container, seeded DB, fake model and channels."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.application.dto import HandleResult, InboundMessage
from clinic_whatsapp_agent.application.ports import TranscriberPort
from clinic_whatsapp_agent.bootstrap import Container, build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id
from tests.support.builders import clinic_now

__all__ = ["AppHarness"]

_ID_RNG = random.Random(20261122)


@dataclass
class AppHarness:
    """One isolated application container with helpers for integration tests."""

    tmp_path: Path
    container: Container
    clock: FrozenClock

    @classmethod
    async def create(
        cls,
        tmp_path: Path,
        *,
        now: datetime | None = None,
        fake_script_paths: list[Path] | None = None,
        default_script: str = "free",
        settings_overrides: dict[str, Any] | None = None,
        transcriber: TranscriberPort | None = None,
    ) -> AppHarness:
        settings = Settings(
            home=tmp_path / "home",
            clock="frozen",
            model_provider="fake",
            embed_provider="fake",
            synthetic_data=True,
            **(settings_overrides or {}),
        )
        clock = FrozenClock(now or clinic_now(hour=12))
        container = await build_container(
            settings,
            clock=clock,
            fake_script_paths=fake_script_paths,
            fake_default_script=default_script,
            fake_strict=False,
            transcriber=transcriber or FakeTranscriber(),
        )
        return cls(tmp_path=tmp_path, container=container, clock=clock)

    async def close(self) -> None:
        """Release the container resources."""
        await self.container.aclose()

    async def send(
        self,
        text: str,
        *,
        phone: str = "+593 99 000 1001",
        client_message_id: str | None = None,
        kind: str = "text",
        display_name: str | None = None,
        media: dict[str, Any] | None = None,
        location: dict[str, Any] | None = None,
    ) -> HandleResult:
        """Send one simulator message through the real conversation service."""
        now = self.clock.now()
        message = InboundMessage(
            channel="simulator",
            external_chat_id=f"sim:{_digits(phone)}",
            external_message_id=client_message_id or new_id("in", now, _ID_RNG),
            sender_id=_digits(phone),
            sender_phone=phone,
            display_name=display_name,
            text=text,
            kind=kind,  # type: ignore[arg-type]
            media=media,
            location=location,
            received_at=now,
        )
        return await self.container.conversation_service.handle_inbound(message)

    def simulator(self) -> Any:
        """Return the registered simulator channel adapter."""
        return self.container.channels.get("simulator")

    async def audit_events(self) -> list[str]:
        """Return every audit event name in append order."""
        entries = await self.container.deps.audit.list(limit=1000)
        return [entry.event for entry in entries]


def _digits(phone: str) -> str:
    return "".join(character for character in phone if character.isdigit())
