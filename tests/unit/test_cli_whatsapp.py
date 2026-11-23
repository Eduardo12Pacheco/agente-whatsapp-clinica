"""``clinic-wa whatsapp`` status, link and unlink flows (T14/S40)."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.channels.webjs import WebjsSidecarError
from clinic_whatsapp_agent.adapters.cli import whatsapp as cli_whatsapp
from clinic_whatsapp_agent.adapters.cli.main import app

_PNG = b"\x89PNG\r\n\x1a\nfake"


class _FakeChannel:
    def __init__(
        self,
        *,
        state: str = "ready",
        error: Exception | None = None,
        qr: str | None = None,
    ) -> None:
        self.state = state
        self.error = error
        self.qr = qr
        self.linked = 0
        self.unlinked = 0
        self.stopped = False

    async def status_payload(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "sidecar_reachable": True,
            "qr_data_url": self.qr,
        }

    async def link(self) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        self.linked += 1
        return {"state": self.state}

    async def unlink(self) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        self.unlinked += 1
        return {"state": "stopped"}

    async def stop(self) -> None:
        self.stopped = True


def _patch_channel(monkeypatch: pytest.MonkeyPatch, channel: _FakeChannel) -> None:
    monkeypatch.setattr(cli_whatsapp, "_channel", lambda settings: channel)


def test_node_version_and_sidecar_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: "/usr/bin/node")
    monkeypatch.setattr(
        cli_whatsapp.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout="v22.13.1\n", returncode=0),
    )
    assert cli_whatsapp._node_version() == (22, 13)
    monkeypatch.setattr(
        cli_whatsapp.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout="no version", returncode=0),
    )
    assert cli_whatsapp._node_version() is None
    monkeypatch.setattr(
        cli_whatsapp.subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(OSError())
    )
    assert cli_whatsapp._node_version() is None

    sidecar = tmp_path / "sidecar"
    (sidecar / "src").mkdir(parents=True)
    (sidecar / "package.json").write_text("{}", encoding="utf-8")
    (sidecar / "src" / "main.js").write_text("", encoding="utf-8")
    settings = cli_whatsapp._settings(tmp_path / "home", sidecar)
    assert cli_whatsapp._sidecar_source(settings) == sidecar


def test_sidecar_source_falls_back_to_repository_and_reports_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = Path(cli_whatsapp.__file__).resolve().parents[4] / "sidecar"
    assert cli_whatsapp._sidecar_source(cli_whatsapp._settings(tmp_path / "home", None)) == (
        repository
    )

    monkeypatch.setattr(cli_whatsapp, "__file__", str(tmp_path / "pkg" / "cli" / "whatsapp.py"))
    monkeypatch.setattr(cli_whatsapp, "files", lambda package: tmp_path / "missing-package")
    assert cli_whatsapp._sidecar_source(cli_whatsapp._settings(tmp_path / "home2", None)) is None


def test_save_qr_decodes_data_url(tmp_path: Path) -> None:
    settings = cli_whatsapp._settings(tmp_path, None)
    path = cli_whatsapp._save_qr(
        settings, f"data:image/png;base64,{base64.b64encode(_PNG).decode()}"
    )
    assert path is not None
    assert path.read_bytes() == _PNG
    assert cli_whatsapp._save_qr(settings, None) is None
    assert cli_whatsapp._save_qr(settings, "not-a-data-url") is None


def test_status_enabled_prints_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINIC_WEBJS_ENABLED", "true")
    channel = _FakeChannel(state="ready")
    _patch_channel(monkeypatch, channel)
    result = CliRunner().invoke(app, ["whatsapp", "status"])
    assert result.exit_code == 0
    assert "ready" in result.output
    assert channel.stopped is True


def test_link_requires_node_and_risk_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: None)
    missing = CliRunner().invoke(app, ["whatsapp", "link", "--i-understand-the-risk"])
    assert missing.exit_code == 3

    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: (20, 0))
    old = CliRunner().invoke(app, ["whatsapp", "link", "--i-understand-the-risk"])
    assert old.exit_code == 3

    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: (22, 12))
    declined = CliRunner().invoke(app, ["whatsapp", "link"], input="NO\n")
    assert declined.exit_code == 2
    assert "Términos de Servicio" in declined.output


def test_link_no_spawn_succeeds_and_saves_qr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    channel = _FakeChannel(qr=f"data:image/png;base64,{base64.b64encode(_PNG).decode()}")
    _patch_channel(monkeypatch, channel)
    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: (22, 12))
    result = CliRunner().invoke(
        app,
        ["whatsapp", "link", "--i-understand-the-risk", "--no-spawn", "--home", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert channel.linked == 1
    assert "QR guardado" in result.output
    assert (tmp_path / "whatsapp" / "qr.png").read_bytes() == _PNG


def test_link_spawn_path_and_timeout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    channel = _FakeChannel(state="qr", qr=None)
    _patch_channel(monkeypatch, channel)
    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: (22, 12))
    source = tmp_path / "sidecar-src"
    source.mkdir()
    monkeypatch.setattr(cli_whatsapp, "_sidecar_source", lambda settings: source)
    monkeypatch.setattr(cli_whatsapp, "_prepare_sidecar", lambda settings, src: source)
    monkeypatch.setattr(
        cli_whatsapp, "_spawn_sidecar", lambda settings, target: SimpleNamespace(pid=1)
    )

    async def healthy(channel: Any, *, budget_s: float = 15.0) -> bool:
        return True

    monkeypatch.setattr(cli_whatsapp, "_wait_health", healthy)
    monkeypatch.setattr(cli_whatsapp, "_LINK_TIMEOUT_S", 0.0)
    timed_out = CliRunner().invoke(
        app,
        ["whatsapp", "link", "--i-understand-the-risk", "--home", str(tmp_path)],
    )
    assert timed_out.exit_code == 1
    assert "3 minutos" in timed_out.output

    monkeypatch.setattr(cli_whatsapp, "_sidecar_source", lambda settings: None)
    unavailable = CliRunner().invoke(
        app,
        ["whatsapp", "link", "--i-understand-the-risk", "--home", str(tmp_path)],
    )
    assert unavailable.exit_code == 3


def test_link_sidecar_error_and_unlink(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    channel = _FakeChannel(error=WebjsSidecarError("boom", status_code=502))
    _patch_channel(monkeypatch, channel)
    monkeypatch.setattr(cli_whatsapp, "_node_version", lambda: (22, 12))
    failed = CliRunner().invoke(
        app,
        ["whatsapp", "link", "--i-understand-the-risk", "--no-spawn", "--home", str(tmp_path)],
    )
    assert failed.exit_code == 3

    ok = _FakeChannel()
    _patch_channel(monkeypatch, ok)
    unlinked = CliRunner().invoke(app, ["whatsapp", "unlink", "--home", str(tmp_path)])
    assert unlinked.exit_code == 0
    assert ok.unlinked == 1

    failed_unlink = _FakeChannel(error=WebjsSidecarError("boom", status_code=502))
    _patch_channel(monkeypatch, failed_unlink)
    broken = CliRunner().invoke(app, ["whatsapp", "unlink", "--home", str(tmp_path)])
    assert broken.exit_code == 3


def test_channel_node_and_prepare_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = cli_whatsapp._settings(tmp_path, None)
    assert cli_whatsapp._channel(settings).name == "webjs"
    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: None)
    assert cli_whatsapp._node_version() is None

    source = tmp_path / "src-sidecar"
    (source / "src").mkdir(parents=True)
    (source / "package.json").write_text("{}", encoding="utf-8")
    (source / "src" / "main.js").write_text("", encoding="utf-8")
    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: "/usr/bin/npm")
    calls: list[list[str]] = []

    def npm_run(args: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append(args)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(cli_whatsapp.subprocess, "run", npm_run)
    target = cli_whatsapp._prepare_sidecar(settings, source)
    assert (target / "package.json").is_file()
    assert calls[0][1:] == ["ci", "--omit=dev"]

    monkeypatch.setattr(
        cli_whatsapp.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr="boom"),
    )
    with pytest.raises(typer.Exit):
        cli_whatsapp._prepare_sidecar(settings, source)

    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: None)
    with pytest.raises(typer.BadParameter):
        cli_whatsapp._prepare_sidecar(settings, source)


def test_spawn_sidecar_and_wait_health(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = cli_whatsapp._settings(tmp_path, None)
    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: "/usr/bin/node")

    class _Process:
        pid = 4321

    monkeypatch.setattr(cli_whatsapp.subprocess, "Popen", lambda *args, **kwargs: _Process())
    process = cli_whatsapp._spawn_sidecar(settings, tmp_path)
    assert process.pid == 4321
    assert (tmp_path / "whatsapp" / "sidecar.pid").read_text() == "4321"
    assert (tmp_path / "logs" / "sidecar.log").exists()

    monkeypatch.setattr(cli_whatsapp.shutil, "which", lambda name: None)
    with pytest.raises(typer.Exit):
        cli_whatsapp._spawn_sidecar(settings, tmp_path)


def test_wait_health_returns_true_then_false() -> None:
    class _Health:
        def __init__(self) -> None:
            self.calls = 0

        async def health(self) -> bool:
            self.calls += 1
            return self.calls >= 1

    assert asyncio.run(cli_whatsapp._wait_health(_Health(), budget_s=1.0)) is True
    assert asyncio.run(cli_whatsapp._wait_health(_Health(), budget_s=0.0)) is False
