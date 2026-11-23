"""Stable SDK facade over the conversation application (S72)."""

from __future__ import annotations

import random
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from clinic_whatsapp_agent.application.dto import HandleResult, InboundMessage
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["ClinicAssistant", "configure_container_factory"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_ContainerFactory = Callable[..., Awaitable[Any]]
_factory: _ContainerFactory | None = None


def configure_container_factory(factory: _ContainerFactory) -> None:
    """Install the composition-root factory (wired by the top-level package).

    Keeping the factory as an injected hook preserves the application layer's
    purity: it never imports ``bootstrap`` or any adapter directly.
    """
    global _factory  # noqa: PLW0603 - one process-wide composition hook
    _factory = factory


class ClinicAssistant:
    """Async SDK entry point: build from settings, handle turns, decide approvals."""

    def __init__(self, settings: Settings, **overrides: Any) -> None:
        self._settings = settings
        self._overrides = dict(overrides)
        self._container: Any = None

    @classmethod
    def from_settings(cls, settings: Settings | None = None, **overrides: Any) -> ClinicAssistant:
        """Create a lazy assistant; open its resources with ``async with``."""
        return cls(settings or Settings(), **overrides)

    async def __aenter__(self) -> ClinicAssistant:
        if _factory is None:
            raise RuntimeError("the SDK container factory is not configured")
        self._container = await _factory(self._settings, **self._overrides)
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if self._container is not None:
            await self._container.aclose()
            self._container = None

    @property
    def container(self) -> Any:
        """Underlying container (services, repositories, graph)."""
        return self._require()

    def _require(self) -> Any:
        if self._container is None:
            raise RuntimeError("ClinicAssistant must be used inside 'async with'")
        return self._container

    async def handle(self, message: InboundMessage) -> HandleResult:
        """Process one normalised inbound message."""
        result: HandleResult = await self._require().conversation_service.handle_inbound(message)
        return result

    async def respond(
        self,
        text: str,
        *,
        channel: str = "simulator",
        external_chat_id: str = "sdk",
        sender_phone: str | None = None,
        display_name: str | None = None,
    ) -> HandleResult:
        """Convenience wrapper that builds one inbound message and handles it."""
        now = datetime.now(UTC)
        message = InboundMessage(
            channel=channel,
            external_chat_id=external_chat_id,
            external_message_id=new_id("in", now, _ID_RNG),
            sender_id=sender_phone or external_chat_id,
            sender_phone=sender_phone,
            display_name=display_name,
            text=text,
            kind="text",
            received_at=now,
        )
        return await self.handle(message)

    async def approve(
        self, approval_id: str, *, decided_by: str = "sdk", reason: str | None = None
    ) -> HandleResult:
        """Approve a pending high-risk call."""
        result: HandleResult = await self._require().approvals_service.approve(
            approval_id, decided_by=decided_by, reason=reason
        )
        return result

    async def reject(
        self, approval_id: str, *, decided_by: str = "sdk", reason: str
    ) -> HandleResult:
        """Reject a pending high-risk call (reason required)."""
        result: HandleResult = await self._require().approvals_service.reject(
            approval_id, decided_by=decided_by, reason=reason
        )
        return result

    async def takeover(self, conversation_id: str, *, operator_id: str = "sdk") -> Any:
        """Make an operator the owner of the conversation."""
        return await self._require().deps.handoff_service.takeover(
            conversation_id, operator_id=operator_id
        )

    async def return_to_agent(self, conversation_id: str, *, note: str | None = None) -> Any:
        """Give the conversation back to the agent."""
        return await self._require().deps.handoff_service.return_to_agent(
            conversation_id, note=note
        )

    def stream(
        self, last_event_id: int | None = None
    ) -> AsyncIterator[tuple[int, str, dict[str, Any]]]:
        """Stream process events (SSE-compatible tuples) after ``last_event_id``."""
        iterator: AsyncIterator[tuple[int, str, dict[str, Any]]] = self._require().events.subscribe(
            last_event_id
        )
        return iterator
