"""The CLI must print its Unicode glyphs on legacy (cp1252) consoles without crashing."""

from __future__ import annotations

import io
import sys

import pytest

from clinic_whatsapp_agent.adapters.cli.console_io import ensure_utf8_streams
from clinic_whatsapp_agent.adapters.cli.main import main


def _cp1252_stream() -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252")


def test_cp1252_streams_are_switched_to_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    stdout, stderr = _cp1252_stream(), _cp1252_stream()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)

    ensure_utf8_streams()

    assert stdout.encoding == "utf-8"
    assert stderr.encoding == "utf-8"
    print("⚙ Consultar mis citas → permitido")
    stdout.flush()
    assert "⚙".encode() in stdout.buffer.getvalue()  # type: ignore[attr-defined]


def test_streams_without_reconfigure_are_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    ensure_utf8_streams()

    assert sys.stdout is stream


def test_cli_callback_switches_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    stdout = _cp1252_stream()
    monkeypatch.setattr(sys, "stdout", stdout)

    main()

    assert stdout.encoding == "utf-8"
