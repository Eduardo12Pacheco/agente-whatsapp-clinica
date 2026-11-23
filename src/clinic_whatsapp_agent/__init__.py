"""Clinic WhatsApp Agent public API (S72).

Everything exported here is the stable, typed SDK surface; adapters and internal
services are intentionally not importable through this module.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from typing import Any

from clinic_whatsapp_agent.application.assistant import (
    ClinicAssistant,
    configure_container_factory,
)
from clinic_whatsapp_agent.application.dto import (
    HandleResult,
    InboundMessage,
    OutboundMessage,
)
from clinic_whatsapp_agent.application.events import (
    AgentEvent,
    ApprovalRequestedEvent,
    ErrorEvent,
    HandoffEvent,
    MessageEvent,
    PolicyDecisionEvent,
    ToolCallEvent,
    VerificationEvent,
)
from clinic_whatsapp_agent.application.ports import (
    ChannelPort,
    ChatModelPort,
    Clock,
    EmbeddingsPort,
)
from clinic_whatsapp_agent.config import Settings

try:
    __version__ = version("clinic-whatsapp-agent")
except PackageNotFoundError:  # pragma: no cover - only when running from a raw checkout
    __version__ = "0.0.0"


async def _container_factory(settings: Settings, **overrides: Any) -> object:
    """Lazy composition root so importing the SDK stays lightweight."""
    from clinic_whatsapp_agent.bootstrap import build_container  # noqa: PLC0415

    return await build_container(settings, **overrides)


configure_container_factory(_container_factory)

__all__ = [
    "AgentEvent",
    "ApprovalRequestedEvent",
    "ChannelPort",
    "ChatModelPort",
    "ClinicAssistant",
    "Clock",
    "EmbeddingsPort",
    "ErrorEvent",
    "HandleResult",
    "HandoffEvent",
    "InboundMessage",
    "MessageEvent",
    "OutboundMessage",
    "PolicyDecisionEvent",
    "Settings",
    "ToolCallEvent",
    "VerificationEvent",
    "__version__",
]
