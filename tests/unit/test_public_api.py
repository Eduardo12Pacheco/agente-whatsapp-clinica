"""The SDK public surface is pinned by a committed snapshot (S72)."""

from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from typing import Any

import clinic_whatsapp_agent as package

_SNAPSHOT = Path(__file__).resolve().parents[1] / "snapshots" / "public_api.json"
_METHODS = (
    "from_settings",
    "handle",
    "respond",
    "stream",
    "approve",
    "reject",
    "takeover",
    "return_to_agent",
    "__aenter__",
    "__aexit__",
)


def _signature(name: str) -> str:
    value: Any = getattr(package, name)
    if name == "AgentEvent":
        return "TypeAlias"
    if name == "Settings":
        # Pydantic's generated __init__ embeds platform-specific env defaults
        # (PosixPath/WindowsPath); the settings fields are pinned by the docs test.
        return "pydantic-settings model (CLINIC_ prefix)"
    try:
        return str(inspect.signature(value))
    except (TypeError, ValueError):
        return f"<{type(value).__name__}>"


def _snapshot() -> dict[str, Any]:
    assistant = package.ClinicAssistant
    return {
        "names": list(package.__all__),
        "signatures": {name: _signature(name) for name in package.__all__},
        "methods": {
            method: str(inspect.signature(getattr(assistant, method))) for method in _METHODS
        },
    }


def test_public_api_matches_snapshot() -> None:
    current = _snapshot()
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        _SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        _SNAPSHOT.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n")
    expected = json.loads(_SNAPSHOT.read_text(encoding="utf-8"))
    assert current == expected


def test_public_surface_is_complete() -> None:
    expected = {
        "ClinicAssistant",
        "Settings",
        "InboundMessage",
        "OutboundMessage",
        "HandleResult",
        "AgentEvent",
        "MessageEvent",
        "ToolCallEvent",
        "PolicyDecisionEvent",
        "VerificationEvent",
        "ApprovalRequestedEvent",
        "HandoffEvent",
        "ErrorEvent",
        "ChannelPort",
        "ChatModelPort",
        "EmbeddingsPort",
        "Clock",
        "__version__",
    }
    assert set(package.__all__) == expected
