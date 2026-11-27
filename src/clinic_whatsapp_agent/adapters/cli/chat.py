"""Interactive terminal chat with tool-call and policy rendering (T9/S38/S73)."""

from __future__ import annotations

import asyncio
import json
import random
import re
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.text import Text

from clinic_whatsapp_agent.adapters.channels.simulator import chat_id_for_phone
from clinic_whatsapp_agent.adapters.cli.render import render_reply, render_turn
from clinic_whatsapp_agent.application.dto import Approval, InboundMessage
from clinic_whatsapp_agent.application.ports import Clock
from clinic_whatsapp_agent.application.services.approvals_service import ApprovalExpired
from clinic_whatsapp_agent.bootstrap import Container, build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["chat_command"]

_DEFAULT_PHONE = "+593 99 000 2001"
_DEFAULT_NAME = "Paciente nuevo"
_CLOCK_RE = re.compile(r"^([+-]?)(\d+)([hmd])$")
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers


class ChatScriptError(RuntimeError):
    """A ``/expect`` assertion failed; the CLI exits with code 1."""


@dataclass
class ChatSession:
    """Mutable terminal state: conversation id, chat id and last reply."""

    container: Container
    external_chat_id: str
    display_name: str | None
    conversation_id: str | None = None
    last_reply: str = ""
    reset_counter: int = 0
    history: list[str] = field(default_factory=list)


def chat_command(  # noqa: PLR0913 - explicit CLI surface from the plan
    persona: str | None = typer.Option(None, "--persona", help="Demo patient id, e.g. P0002."),
    phone: str | None = typer.Option(None, "--phone", help="Simulated phone number."),
    model: str = typer.Option(
        "ollama", "--model", help="Chat model provider: ollama, openai or fake."
    ),
    fake_script: str | None = typer.Option(
        None, "--fake-script", help="Bundled script id or path for the fake model."
    ),
    script: Path | None = typer.Option(
        None, "--script", help="Non-interactive script file (one patient message per line)."
    ),
    clock: str = typer.Option(
        "demo", "--clock", help="Clock mode: frozen (demo 2026-12-01 12:00) or demo."
    ),
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
    no_color: bool = typer.Option(False, "--no-color", help="Disable ANSI colours."),
    with_reminders: bool = typer.Option(
        False, "--with-reminders", help="Attach reminder and approval-expiry schedulers."
    ),
) -> None:
    """Interactive Rich REPL against the agent (fake model by default scripts)."""
    if model not in {"ollama", "openai", "fake"}:
        raise typer.BadParameter("model must be ollama, openai or fake")
    if clock not in {"frozen", "demo", "system"}:
        raise typer.BadParameter("clock must be frozen, demo or system")
    try:
        asyncio.run(
            _run_chat(
                persona=persona,
                phone=phone,
                model=model,
                fake_script=fake_script,
                script=script,
                clock=clock,
                home=home,
                no_color=no_color,
                with_reminders=with_reminders,
            )
        )
    except ChatScriptError as error:
        typer.echo(f"script assertion failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    except KeyboardInterrupt as error:  # pragma: no cover - interactive only
        raise typer.Exit(code=130) from error


async def _run_chat(  # noqa: PLR0913 - explicit CLI surface
    *,
    persona: str | None,
    phone: str | None,
    model: str,
    fake_script: str | None,
    script: Path | None,
    clock: str,
    home: Path | None,
    no_color: bool,
    with_reminders: bool,
) -> None:
    console = Console(no_color=no_color, highlight=False)
    settings = _settings(home=home, model=model, clock=clock)
    paths, default_script = _fake_script_options(fake_script, model)
    container = await build_container(
        settings,
        fake_script_paths=paths,
        fake_default_script=default_script,
        fake_strict=False,
    )
    try:
        resolved = await _resolve_patient(container, persona, phone)
        if resolved is None:
            raise typer.BadParameter(f"persona {persona!r} does not exist")
        display_name, sender_phone = resolved
        session = ChatSession(
            container=container,
            external_chat_id=chat_id_for_phone(sender_phone),
            display_name=display_name,
        )
        workers = (container.reminder_scheduler, container.approval_expiry_worker)
        if with_reminders:
            for worker in workers:
                await worker.start()
            console.print(
                Text(
                    "Recordatorios y aprobaciones vencidas activos. Use /reminders run "
                    "para ejecutar un barrido.",
                    style="dim",
                )
            )
        try:
            if script is not None:
                await _run_script(console, session, script)
            else:
                await _interactive(console, session)
        finally:
            for worker in workers:
                await worker.stop()
    finally:
        await container.aclose()


def _settings(*, home: Path | None, model: str, clock: str) -> Settings:
    values: dict[str, object] = {
        "model_provider": model,
        "clock": clock,
        "embed_provider": "fake" if model == "fake" else "ollama",
    }
    if home is not None:
        values["home"] = home
    return Settings(**values)  # type: ignore[arg-type]


def _fake_script_options(
    fake_script: str | None, model: str
) -> tuple[list[Path] | None, str | None]:
    if model != "fake":
        return None, None
    selected = fake_script or "demo_booking"
    candidate = Path(selected)
    if candidate.is_file():
        data = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
        script_id = str(data.get("script_id") or candidate.stem)
        return [candidate], script_id
    if selected.endswith((".yaml", ".yml")):
        raise typer.BadParameter(f"fake script file not found: {selected}")
    return None, selected


async def _resolve_patient(
    container: Container, persona: str | None, phone: str | None
) -> tuple[str, str] | None:
    if persona is None:
        return _DEFAULT_NAME, phone or _DEFAULT_PHONE
    patient = await container.deps.patients.get(persona)
    if patient is None:
        return None
    return patient.full_name, phone or patient.phone or _DEFAULT_PHONE


async def _interactive(console: Console, session: ChatSession) -> None:
    console.print(
        Text(
            "Sesión simulada de WhatsApp. Comandos: /approve /reject <motivo> /takeover "
            "/return /operator <texto> /clock +24h /reminders run /state /trace /reset /quit",
            style="dim",
        )
    )
    while True:
        try:
            line = console.input("[bold]Usted:[/bold] ").strip()
        except EOFError:
            break
        if not line:
            continue
        if line.startswith("/"):
            if await _slash(console, session, line):
                break
            continue
        await _send(console, session, line)


async def _run_script(console: Console, session: ChatSession, path: Path) -> None:
    if not path.is_file():
        raise typer.BadParameter(f"script file not found: {path}")
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("/"):
            await _slash(console, session, line)
            continue
        await _send(console, session, line)


async def _send(console: Console, session: ChatSession, text: str) -> None:
    now = session.container.clock.now()
    result = await session.container.conversation_service.handle_inbound(
        InboundMessage(
            channel="simulator",
            external_chat_id=session.external_chat_id,
            external_message_id=new_id("in", now, _ID_RNG),
            sender_id=session.external_chat_id,
            sender_phone=session.external_chat_id.removeprefix("sim:"),
            display_name=session.display_name,
            text=text,
            kind="text",
            received_at=now,
        )
    )
    session.conversation_id = result.conversation_id
    render_turn(console, patient_text=text, events=result.events)
    for reply in result.replies:
        session.last_reply = reply.text
        session.history.append(reply.text)
        render_reply(console, reply.text)


async def _slash(  # noqa: PLR0911, PLR0912 - one branch per slash command
    console: Console, session: ChatSession, line: str
) -> bool:
    command, _, argument = line.partition(" ")
    command = command.strip()
    argument = argument.strip()
    if command == "/quit":
        return True
    if command == "/expect":
        expected = _unquote(argument)
        if expected not in session.last_reply:
            raise ChatScriptError(f"expected {expected!r} in {session.last_reply!r}")
        console.print(Text("✓ expectativa cumplida", style="green"))
        return False
    if command == "/approve":
        await _decide(console, session, approved=True)
        return False
    if command == "/reject":
        if not argument:
            console.print(Text("uso: /reject <motivo>", style="red"))
            return False
        await _decide(console, session, approved=False, reason=argument)
        return False
    if command == "/takeover":
        await _takeover(console, session)
        return False
    if command == "/return":
        await _return(console, session)
        return False
    if command == "/operator":
        await _operator(console, session, argument)
        return False
    if command == "/clock":
        _advance_clock(console, session.container.clock, argument)
        return False
    if command == "/reminders":
        if argument not in {"run", "run-due"}:
            console.print(Text("uso: /reminders run", style="red"))
            return False
        result = await session.container.reminder_scheduler.run_once()
        console.print(
            Text(
                f"Recordatorios: enviados={result.sent} omitidos={result.skipped}",
                style="dim",
            )
        )
        if result.texts:
            session.last_reply = result.texts[-1]
            session.history.append(result.texts[-1])
            render_reply(console, result.texts[-1])
        return False
    if command == "/state":
        await _print_state(console, session)
        return False
    if command == "/trace":
        await _print_trace(console, session)
        return False
    if command == "/reset":
        session.reset_counter += 1
        session.conversation_id = None
        base = session.external_chat_id.split(":")
        session.external_chat_id = f"{base[0]}:{base[1]}:{session.reset_counter}"
        session.last_reply = ""
        console.print(Text("Conversación reiniciada.", style="dim"))
        return False
    console.print(Text(f"comando desconocido: {command}", style="red"))
    return False


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1]
    return text


async def _pending_for(session: ChatSession) -> list[Approval]:
    approvals = await session.container.approvals_service.list(status="pending")
    return [
        approval for approval in approvals if approval.conversation_id == session.conversation_id
    ]


async def _decide(
    console: Console,
    session: ChatSession,
    *,
    approved: bool,
    reason: str | None = None,
) -> None:
    pending = await _pending_for(session)
    if not pending:
        console.print(Text("No hay aprobaciones pendientes.", style="yellow"))
        return
    approval = pending[0]
    try:
        if approved:
            result = await session.container.approvals_service.approve(
                approval.id, decided_by="cli_recepcion"
            )
        else:
            result = await session.container.approvals_service.reject(
                approval.id, decided_by="cli_recepcion", reason=reason or ""
            )
    except ApprovalExpired:
        session.last_reply = MSG.approval_expired_decision
        session.history.append(MSG.approval_expired_decision)
        console.print(Text(MSG.approval_expired_decision, style="yellow"))
        return
    for reply in result.replies:
        session.last_reply = reply.text
        session.history.append(reply.text)
        render_reply(console, reply.text)


async def _takeover(console: Console, session: ChatSession) -> None:
    if not session.conversation_id:
        console.print(Text("Aún no hay conversación.", style="yellow"))
        return
    await session.container.deps.handoff_service.takeover(
        session.conversation_id, operator_id="cli_recepcion"
    )
    console.print(Text("Conversación tomada por recepción.", style="cyan"))


async def _return(console: Console, session: ChatSession) -> None:
    if not session.conversation_id:
        console.print(Text("Aún no hay conversación.", style="yellow"))
        return
    await session.container.deps.handoff_service.return_to_agent(session.conversation_id)
    console.print(Text("Conversación devuelta al agente.", style="cyan"))


async def _operator(console: Console, session: ChatSession, text: str) -> None:
    if not session.conversation_id or not text:
        console.print(Text("uso: /operator <texto>", style="red"))
        return
    await session.container.deps.handoff_service.operator_send(
        session.conversation_id, text, operator_id="cli_recepcion"
    )
    render_reply(console, text, title="Recepción")


def _advance_clock(console: Console, clock: Clock, argument: str) -> None:
    match = _CLOCK_RE.match(argument.replace(" ", ""))
    if match is None:
        console.print(Text("uso: /clock +24h", style="red"))
        return
    sign, amount, unit = match.groups()
    field = {"h": "hours", "m": "minutes", "d": "days"}[unit]
    delta = timedelta(**{field: int(amount)})
    advance = getattr(clock, "advance", None)
    if not callable(advance):
        console.print(Text("Este reloj no se puede avanzar.", style="red"))
        return
    advance(-delta if sign == "-" else delta)
    console.print(Text(f"Reloj: {clock.local_now().isoformat()}", style="dim"))


async def _print_state(console: Console, session: ChatSession) -> None:
    if not session.conversation_id:
        console.print(Text("Aún no hay conversación.", style="yellow"))
        return
    config = {"configurable": {"thread_id": session.conversation_id}}
    snapshot = await session.container.graph.aget_state(config)
    values = dict(snapshot.values)
    concise = {
        "verification": values.get("verification"),
        "approval": values.get("approval"),
        "risk_score": values.get("risk_score"),
        "notice_sent": values.get("notice_sent"),
        "summary": values.get("summary"),
        "messages": len(values.get("messages", [])),
    }
    console.print(Text(json.dumps(concise, ensure_ascii=False, indent=2), style="dim"))


async def _print_trace(console: Console, session: ChatSession) -> None:
    if not session.conversation_id:
        console.print(Text("Aún no hay conversación.", style="yellow"))
        return
    traces = await session.container.traces.list(conversation_id=session.conversation_id, limit=1)
    if not traces:
        console.print(Text("Sin trazas todavía.", style="yellow"))
        return
    trace = traces[0]
    console.print(
        Text(
            f"traza {trace.run_id} · {trace.duration_ms} ms · "
            f"tokens {trace.input_tokens}/{trace.output_tokens}",
            style="dim",
        )
    )
    for step in trace.steps:
        console.print(
            Text(
                f"  {step.get('node')}: {step.get('duration_ms')} ms ({step.get('status')})",
                style="dim",
            )
        )
