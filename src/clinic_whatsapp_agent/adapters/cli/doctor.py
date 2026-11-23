"""``clinic-wa doctor``: environment and dependency diagnostics (D33)."""

from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

import typer

from clinic_whatsapp_agent.adapters.llm.factory import build_chat_model
from clinic_whatsapp_agent.adapters.llm.ollama import (
    PULL_COMMAND,
    UP_COMMAND,
)
from clinic_whatsapp_agent.adapters.llm.openai import _INSTALL_HINT
from clinic_whatsapp_agent.config import Settings

__all__ = ["Check", "DoctorReport", "doctor", "render_report", "run_doctor"]

Status = Literal["ok", "warn", "fail", "skip"]
_CHECK_TIMEOUT_S = 3.0
_MINIMUM_PYTHON = (3, 12)
_NODE_MINIMUM = (22, 12)
_HTTP_TOO_MANY_REQUESTS = 429
_EXIT_ENVIRONMENT = 3


@dataclass(frozen=True, slots=True)
class Check:
    """One diagnostic result."""

    name: str
    status: Status
    detail: str
    exit_code: int = 0


@dataclass(frozen=True, slots=True)
class DoctorReport:
    """Ordered diagnostics and the process exit code they imply."""

    checks: tuple[Check, ...]

    @property
    def exit_code(self) -> int:
        """3 for an Ollama environment problem, 1 for other required failures."""
        failures = [check for check in self.checks if check.status == "fail"]
        if not failures:
            return 0
        if any(check.exit_code == _EXIT_ENVIRONMENT for check in failures):
            return _EXIT_ENVIRONMENT
        return 1


def _python_check() -> Check:
    version = ".".join(str(part) for part in sys.version_info[:3])
    if sys.version_info < _MINIMUM_PYTHON:
        return Check("python", "fail", f"{version} (Python >= 3.12 required)")
    return Check("python", "ok", version)


def _platform_check() -> Check:
    return Check("platform", "ok", f"{platform.system().lower()}-{platform.machine()}")


def _data_dir_check(home: Path) -> Check:
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / ".doctor-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return Check("data-dir", "fail", f"{home} is not writable: {exc}")
    return Check("data-dir", "ok", f"{home} is writable")


def _sqlite_check() -> Check:
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE VIRTUAL TABLE probe USING fts5(text)")
        connection.execute("SELECT count(*) FROM probe")
    except sqlite3.Error as exc:
        return Check("sqlite", "fail", f"{sqlite3.sqlite_version} without FTS5: {exc}")
    finally:
        connection.close()
    return Check("sqlite", "ok", f"{sqlite3.sqlite_version} with FTS5")


def _sqlite_vec_check() -> Check:
    try:
        import sqlite_vec  # type: ignore[import-untyped]  # noqa: PLC0415
    except ImportError:
        return Check("sqlite-vec", "ok", "fallback (sqlite-vec package not installed)")
    connection = sqlite3.connect(":memory:")
    try:
        if not hasattr(connection, "enable_load_extension"):
            return Check("sqlite-vec", "ok", "fallback (extension loading disabled)")
        connection.enable_load_extension(True)
        sqlite_vec.load(connection)
        connection.enable_load_extension(False)
        row = connection.execute("SELECT vec_version()").fetchone()
        version = row[0] if row else "unknown"
        return Check("sqlite-vec", "ok", f"loaded ({version})")
    except (sqlite3.Error, OSError, AttributeError) as exc:
        return Check("sqlite-vec", "ok", f"fallback ({exc})")
    finally:
        connection.close()


def _knowledge_index_check(name: str, path: Path) -> Check:
    if not path.exists():
        return Check(name, "warn", "not built (run: clinic-wa knowledge reindex)")
    try:
        connection = sqlite3.connect(path)
        try:
            documents = connection.execute("SELECT count(*) FROM documents").fetchone()
            chunks = connection.execute("SELECT count(*) FROM chunks").fetchone()
            row = connection.execute("SELECT value FROM meta WHERE key = 'embedder_id'").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        return Check(name, "warn", f"{path.name} is unreadable: {exc}")
    embedder = row[0] if row else "unknown"
    return Check(
        name,
        "ok",
        f"{documents[0] if documents else 0} documents, "
        f"{chunks[0] if chunks else 0} chunks, embedder {embedder}",
    )


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _ports_check(settings: Settings) -> Check:
    app_port = settings.port
    sidecar_port = 21010
    busy = [str(port) for port in (app_port, sidecar_port) if not _port_free(port)]
    if busy:
        return Check(
            "ports",
            "warn",
            f"busy: {', '.join(busy)} (stop the other process before serving)",
        )
    return Check("ports", "ok", f"{app_port} and {sidecar_port} are free")


def _ollama_check(settings: Settings, *, offline: bool) -> Check:
    if offline:
        return Check("ollama", "skip", "skipped (offline)")
    if settings.model_provider != "ollama":
        return Check("ollama", "skip", f"skipped (provider {settings.model_provider})")
    adapter = build_chat_model(settings)
    health = asyncio.run(adapter.health())
    if health.ok:
        return Check("ollama", "ok", health.detail or f"{settings.chat_model} is ready")
    detail = health.detail or "Ollama is unavailable"
    if UP_COMMAND not in detail:
        detail = f"{detail}. Start it with: {UP_COMMAND}"
    if PULL_COMMAND not in detail:
        detail = f"{detail}. Pull the model with: {PULL_COMMAND}"
    return Check("ollama", "fail", detail, exit_code=3)


def _openai_check(settings: Settings, *, offline: bool) -> Check:
    if offline:
        return Check("openai", "skip", "skipped (offline)")
    if settings.model_provider != "openai":
        return Check("openai", "skip", f"skipped (provider {settings.model_provider})")
    if find_spec("langchain_openai") is None:
        return Check("openai", "fail", f"langchain-openai missing; run: {_INSTALL_HINT}")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return Check(
            "openai",
            "fail",
            "OPENAI_API_KEY is not set (environment or Ajustes secret store)",
        )
    return Check("openai", "ok", "API key configured (not verified to avoid cost)")


def _voice_check(settings: Settings) -> Check:
    if find_spec("faster_whisper") is None:
        return Check("voice", "skip", "faster-whisper not installed (optional [voice] extra)")
    model_dir = settings.voice_model_dir
    if not model_dir.is_dir():
        return Check("voice", "warn", f"{model_dir} is missing; run: clinic-wa voice fetch-model")
    return Check("voice", "ok", f"faster-whisper installed; model at {model_dir}")


def _node_check(settings: Settings) -> Check:
    node = shutil.which("node")
    if node is None:
        return Check("node", "warn", "node not found (WhatsApp sidecar disabled)")
    try:
        completed = subprocess.run(  # noqa: S603 - fixed executable, no shell
            [node, "--version"],
            capture_output=True,
            text=True,
            timeout=_CHECK_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return Check("node", "warn", f"cannot run node: {exc}")
    raw = completed.stdout.strip().removeprefix("v")
    match = re.match(r"(\d+)\.(\d+)", raw)
    if match is None:
        return Check("node", "warn", f"unrecognised node version {raw!r}")
    version = (int(match.group(1)), int(match.group(2)))
    if version < _NODE_MINIMUM:
        return Check("node", "warn", f"node {raw} is older than 22.12; sidecar will be unavailable")
    if settings.sidecar_dir is not None and not settings.sidecar_dir.is_dir():
        return Check("node", "warn", f"node {raw}; sidecar dir {settings.sidecar_dir} missing")
    return Check("node", "ok", f"node {raw}")


def run_doctor(settings: Settings | None = None, *, offline: bool = False) -> DoctorReport:
    """Run every diagnostic in a deterministic order."""
    resolved = settings or Settings()
    checks = (
        _python_check(),
        _platform_check(),
        _data_dir_check(resolved.home),
        _sqlite_check(),
        _sqlite_vec_check(),
        _knowledge_index_check("knowledge-public", resolved.knowledge_public_path),
        _knowledge_index_check("knowledge-operator", resolved.knowledge_operator_path),
        _ports_check(resolved),
        _ollama_check(resolved, offline=offline),
        _openai_check(resolved, offline=offline),
        _voice_check(resolved),
        _node_check(resolved),
    )
    return DoctorReport(checks=checks)


def render_report(report: DoctorReport) -> str:
    """Render the plain-text report (one check per line)."""
    lines: list[str] = []
    for check in report.checks:
        if check.status == "fail":
            lines.append(f"{check.name}: FAILED - {check.detail}")
        elif check.status == "warn":
            lines.append(f"{check.name}: warning - {check.detail}")
        else:
            lines.append(f"{check.name}: {check.detail}")
    lines.append(f"result: exit code {report.exit_code}")
    return "\n".join(lines)


def doctor(
    offline: bool = typer.Option(False, "--offline", help="Skip Ollama and OpenAI checks."),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """Check Python, SQLite, models, ports and optional dependencies."""
    report = run_doctor(Settings(), offline=offline)
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "checks": [
                        {
                            "name": check.name,
                            "status": check.status,
                            "detail": check.detail,
                        }
                        for check in report.checks
                    ],
                    "exit_code": report.exit_code,
                },
                ensure_ascii=False,
            )
        )
    else:
        typer.echo(render_report(report))
    if report.exit_code != 0:
        raise typer.Exit(code=report.exit_code)
