"""Rich rendering helpers for the terminal chat (D33/T9)."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from clinic_whatsapp_agent.application.events import (
    AgentEvent,
    ApprovalRequestedEvent,
    HandoffEvent,
    MessageEvent,
    PolicyDecisionEvent,
    ToolCallEvent,
    VerificationEvent,
)

__all__ = ["format_args", "render_event", "render_reply", "render_turn"]


def format_args(args: dict[str, Any]) -> str:
    """Render tool arguments compactly without Rich markup."""
    if not args:
        return ""
    parts = []
    for key, value in args.items():
        parts.append(f"{key}={value!r}")
    return ", ".join(parts)


def _tool_text(event: ToolCallEvent) -> Text:
    label = f"{event.tool}({format_args(event.args)})"
    if event.decision == "allow":
        line = f"⚙ {label} → permitido ({event.duration_ms:.0f} ms)"
        return Text(line, style="dim")
    if event.decision == "deny":
        line = f"✗ {label} → denegado ({event.detail or event.rule or 'policy'})"
        return Text(line, style="red")
    line = f"⏸ {label} → aprobación requerida ({event.rule or event.detail or ''})"
    return Text(line, style="yellow")


def render_event(console: Console, event: AgentEvent) -> None:
    """Print one typed agent event as a compact CLI line."""
    if isinstance(event, ToolCallEvent):
        console.print(_tool_text(event))
    elif isinstance(event, PolicyDecisionEvent):
        if event.decision == "blocked_output":
            console.print(Text("✗ salida bloqueada por el filtro de políticas", style="red"))
        elif event.decision == "guardrail":
            console.print(Text(f"! guardrail: {event.code}", style="yellow"))
    elif isinstance(event, VerificationEvent):
        if event.verified:
            console.print(Text(f"✓ verificación: {event.patient_id or 'ok'}", style="green"))
        elif event.locked:
            console.print(Text("✗ verificación bloqueada", style="red"))
    elif isinstance(event, ApprovalRequestedEvent):
        console.print(
            Text(
                f"⏸ aprobación requerida: {event.rule} — {event.description}",
                style="yellow",
            )
        )
    elif isinstance(event, HandoffEvent):
        console.print(
            Text(
                f"↪ traspaso a recepción ({event.reason}) ticket={event.ticket_id}",
                style="cyan",
            )
        )
    elif isinstance(event, MessageEvent):
        del event  # rendered in the reply panel
    else:
        detail = getattr(event, "detail", "")
        console.print(Text(f"! {type(event).__name__}: {detail}", style="red"))


def render_reply(console: Console, text: str, *, title: str = "Agente") -> None:
    """Print the agent reply in a readable panel."""
    console.print(Panel(Text(text), title=title, border_style="cyan", expand=False))


def render_turn(console: Console, *, patient_text: str, events: tuple[AgentEvent, ...]) -> None:
    """Print the patient message and every timeline event of the turn."""
    console.print(Text(f"Usted: {patient_text}", style="bold"))
    for event in events:
        render_event(console, event)
