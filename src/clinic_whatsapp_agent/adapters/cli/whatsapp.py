"""``clinic-wa whatsapp``: link, inspect and unlink the unofficial channel (T14).

Linking is deliberately gated behind an explicit Terms-of-Service acknowledgement
(S40). The browser/session lifecycle belongs to the Node sidecar; this module
only locates its sources, installs production dependencies, spawns it and talks
to it over signed localhost HTTP (D21).
"""

from __future__ import annotations

import asyncio
import base64
import os
import re
import shutil
import subprocess
import sys
import time
from importlib.resources import files
from pathlib import Path
from typing import Any

import httpx
import typer

from clinic_whatsapp_agent.adapters.channels.webjs import (
    WebjsChannel,
    WebjsSidecarError,
    shared_secret,
)
from clinic_whatsapp_agent.adapters.clock import SystemClock
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["whatsapp_app"]

whatsapp_app = typer.Typer(
    name="whatsapp",
    help="Unofficial WhatsApp channel (whatsapp-web.js sidecar).",
    no_args_is_help=True,
)
_MIN_NODE = (22, 12)
_LINK_TIMEOUT_S = 180.0


def _settings(home: Path | None, sidecar_dir: Path | None) -> Settings:
    overrides: dict[str, Any] = {}
    if home is not None:
        overrides["home"] = home
    if sidecar_dir is not None:
        overrides["sidecar_dir"] = sidecar_dir
    return Settings(**overrides)


def _channel(settings: Settings) -> WebjsChannel:
    return WebjsChannel(settings, SystemClock())


def _node_version() -> tuple[int, int] | None:
    executable = shutil.which("node")
    if executable is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603 - fixed executable path from PATH
            [executable, "--version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"v(\d+)\.(\d+)", result.stdout)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def _sidecar_source(settings: Settings) -> Path | None:
    candidates: list[Path] = []
    if settings.sidecar_dir is not None:
        candidates.append(settings.sidecar_dir)
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        candidates.append(Path(str(frozen)) / "sidecar")
    candidates.append(Path(str(files("clinic_whatsapp_agent").joinpath("sidecar_src"))))
    candidates.append(Path(__file__).resolve().parents[4] / "sidecar")
    for candidate in candidates:
        if (candidate / "package.json").is_file() and (candidate / "src" / "main.js").is_file():
            return candidate
    return None


def _prepare_sidecar(settings: Settings, source: Path) -> Path:
    target = settings.home / "whatsapp" / "sidecar"
    if source.resolve() != target.resolve():
        target.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            source,
            target,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("node_modules", "test", ".git"),
        )
    npm = shutil.which("npm")
    if npm is None:
        raise typer.BadParameter("npm is not installed; Node >= 22.12 is required.")
    result = subprocess.run(  # noqa: S603 - fixed npm path from PATH
        [npm, "ci", "--omit=dev"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        typer.echo(result.stderr.strip() or "npm ci failed", err=True)
        raise typer.Exit(code=3)
    return target


def _spawn_sidecar(settings: Settings, target: Path) -> subprocess.Popen[bytes]:
    node = shutil.which("node")
    if node is None:
        raise typer.Exit(code=3)
    log_path = settings.home / "logs" / "sidecar.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["SIDECAR_SECRET"] = shared_secret(settings)
    env["SIDECAR_DATA_DIR"] = str(settings.home / "whatsapp")
    parsed = httpx.URL(settings.webjs_sidecar_url)
    env["SIDECAR_PORT"] = str(parsed.port or 21010)
    env["SIDECAR_HOST"] = "127.0.0.1"
    with log_path.open("ab") as log:
        process = subprocess.Popen(  # noqa: S603 - fixed node path from PATH
            [node, "src/main.js"],
            cwd=target,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    (settings.home / "whatsapp" / "sidecar.pid").write_text(str(process.pid), encoding="utf-8")
    return process


async def _wait_health(channel: WebjsChannel, *, budget_s: float = 15.0) -> bool:
    deadline = time.monotonic() + budget_s
    while time.monotonic() < deadline:
        if await channel.health():
            return True
        await asyncio.sleep(0.5)
    return False


def _save_qr(settings: Settings, data_url: str | None) -> Path | None:
    if not data_url or "," not in data_url:
        return None
    encoded = data_url.split(",", 1)[1]
    try:
        raw = base64.b64decode(encoded)
    except ValueError:
        return None
    target = settings.home / "whatsapp" / "qr.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return target


@whatsapp_app.command("status")
def whatsapp_status(
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
    sidecar_dir: Path | None = typer.Option(None, "--sidecar-dir", help="Sidecar sources path."),
) -> None:
    """Print the webjs channel and sidecar state."""
    settings = _settings(home, sidecar_dir)
    if not settings.webjs_enabled:
        typer.echo("WhatsApp (webjs): desactivado")
        return
    channel = _channel(settings)

    async def run() -> dict[str, Any]:
        try:
            return await channel.status_payload()
        finally:
            await channel.stop()

    payload = asyncio.run(run())
    state = payload.get("state", "stopped")
    reachable = "sí" if payload.get("sidecar_reachable") else "no"
    typer.echo(f"WhatsApp (webjs): {state} (sidecar alcanzable: {reachable})")


@whatsapp_app.command("link")
def whatsapp_link(
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
    sidecar_dir: Path | None = typer.Option(None, "--sidecar-dir", help="Sidecar sources path."),
    i_understand_the_risk: bool = typer.Option(
        False,
        "--i-understand-the-risk",
        help="Skip the interactive ENTIENDO confirmation (ToS risk acknowledged).",
    ),
    no_spawn: bool = typer.Option(
        False, "--no-spawn", help="Do not start the sidecar; only request the link."
    ),
) -> None:
    """Link a WhatsApp number through the unofficial sidecar (risky, opt-in)."""
    settings = _settings(home, sidecar_dir)
    version = _node_version()
    if version is None:
        typer.echo("Node.js >= 22.12 is required but was not found.", err=True)
        raise typer.Exit(code=3)
    if version < _MIN_NODE:
        typer.echo(
            f"Node.js {version[0]}.{version[1]} is too old; >= 22.12 is required.",
            err=True,
        )
        raise typer.Exit(code=3)
    typer.echo(MSG.webjs_risk_text)
    if not i_understand_the_risk:
        answer = typer.prompt("Escriba ENTIENDO para continuar")
        if answer.strip() != "ENTIENDO":
            typer.echo("Vinculación cancelada: no se confirmó el riesgo.", err=True)
            raise typer.Exit(code=2)
    channel = _channel(settings)

    async def run() -> int:
        try:
            if not no_spawn:
                source = _sidecar_source(settings)
                if source is None:
                    typer.echo("No se encontraron las fuentes del sidecar.", err=True)
                    return 3
                target = _prepare_sidecar(settings, source)
                _spawn_sidecar(settings, target)
                if not await _wait_health(channel):
                    typer.echo("El sidecar no respondió en /v1/health.", err=True)
                    return 3
            await channel.link()
            deadline = time.monotonic() + _LINK_TIMEOUT_S
            while time.monotonic() < deadline:
                payload = await channel.status_payload()
                state = str(payload.get("state"))
                if state in {"qr", "authenticated", "ready"}:
                    qr = _save_qr(settings, payload.get("qr_data_url"))
                    if qr is not None:
                        typer.echo(f"QR guardado en {qr}")
                        typer.echo("También puede escanear el QR en Ajustes > Canales")
                    if state == "ready":
                        typer.echo("WhatsApp (webjs): conectado")
                        return 0
                await asyncio.sleep(2)
            typer.echo("La vinculación no terminó en 3 minutos.", err=True)
            return 1
        except WebjsSidecarError as error:
            typer.echo(f"El sidecar rechazó la solicitud: {error.detail}", err=True)
            return 3
        finally:
            await channel.stop()

    raise typer.Exit(code=asyncio.run(run()))


@whatsapp_app.command("unlink")
def whatsapp_unlink(
    home: Path | None = typer.Option(None, "--home", help="Data directory (CLINIC_HOME)."),
    sidecar_dir: Path | None = typer.Option(None, "--sidecar-dir", help="Sidecar sources path."),
) -> None:
    """Log out and delete the local WhatsApp session through the sidecar."""
    settings = _settings(home, sidecar_dir)
    channel = _channel(settings)

    async def run() -> int:
        try:
            await channel.unlink()
            typer.echo("WhatsApp (webjs): desvinculado")
            return 0
        except WebjsSidecarError as error:
            typer.echo(f"No se pudo desvincular: {error.detail}", err=True)
            return 3
        finally:
            await channel.stop()

    raise typer.Exit(code=asyncio.run(run()))
