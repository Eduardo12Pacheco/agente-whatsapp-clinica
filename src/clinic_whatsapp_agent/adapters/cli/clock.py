"""Demo-clock inspection and control (S35/D15).

The demo clock lives in-process, so ``advance``/``reset`` only affect the clock
instance created by the command; inside an interactive session use ``/clock``.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta

import typer

from clinic_whatsapp_agent.bootstrap import build_clock
from clinic_whatsapp_agent.config import ClockMode, Settings

clock_app = typer.Typer(
    name="clock",
    help="Show, advance or reset the demonstration clock.",
    no_args_is_help=True,
)

_DURATION_RE = re.compile(r"^([+-]?)(\d+)([hmd])$")


def _clock(mode: ClockMode) -> object:
    return build_clock(Settings(clock=mode), mode=mode)


def _parse_duration(value: str) -> timedelta:
    match = _DURATION_RE.match(value.replace(" ", ""))
    if match is None:
        raise typer.BadParameter("duration must look like +1h, +30m or +2d")
    sign, amount, unit = match.groups()
    field = {"h": "hours", "m": "minutes", "d": "days"}[unit]
    delta = timedelta(**{field: int(amount)})
    return -delta if sign == "-" else delta


@clock_app.command("show")
def clock_show(
    mode: ClockMode = typer.Option("demo", "--mode", help="Clock mode: demo, frozen or system."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON."),
) -> None:
    """Print the current instant in UTC and clinic-local time."""
    clock = _clock(mode)
    values = {
        "mode": mode,
        "now": clock.now().isoformat(),  # type: ignore[attr-defined]
        "local_now": clock.local_now().isoformat(),  # type: ignore[attr-defined]
    }
    if as_json:
        typer.echo(json.dumps(values))
        return
    typer.echo(f"{values['mode']}: {values['local_now']} ({values['now']})")


@clock_app.command("advance")
def clock_advance(
    delta: str = typer.Argument(..., help="Duration to advance, e.g. +24h or +30m."),
    mode: ClockMode = typer.Option("demo", "--mode", help="Clock mode: demo or frozen."),
) -> None:
    """Advance a process-local demo or frozen clock and print the new time."""
    clock = _clock(mode)
    advance = getattr(clock, "advance", None)
    if not callable(advance):
        typer.echo("The system clock cannot be advanced.", err=True)
        raise typer.Exit(code=2)
    advance(_parse_duration(delta))
    typer.echo(clock.local_now().isoformat())  # type: ignore[attr-defined]


@clock_app.command("reset")
def clock_reset(
    mode: ClockMode = typer.Option("demo", "--mode", help="Clock mode: demo."),
) -> None:
    """Reset a process-local demo clock to its anchor."""
    clock = _clock(mode)
    reset = getattr(clock, "reset", None)
    if not callable(reset):
        typer.echo("Only the demo clock can be reset.", err=True)
        raise typer.Exit(code=2)
    reset()
    typer.echo(clock.local_now().isoformat())  # type: ignore[attr-defined]
