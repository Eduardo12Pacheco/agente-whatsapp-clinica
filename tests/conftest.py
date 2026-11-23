"""Shared pytest configuration and safety fixtures."""

from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

settings.register_profile(
    "ci",
    derandomize=True,
    max_examples=200,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci")


def _is_loopback(host: object) -> bool:
    if host in (None, "", "localhost"):
        return True
    if not isinstance(host, str):
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that opens a non-loopback network connection."""
    original_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) and address else address
        if not _is_loopback(host):
            raise RuntimeError(f"Network access is disabled in tests (tried {address!r})")
        original_connect(self, address)  # type: ignore[arg-type]

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


@pytest.fixture
def tmp_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point CLINIC_HOME at a temporary directory for the test."""
    home = tmp_path / "clinic-home"
    home.mkdir()
    monkeypatch.setenv("CLINIC_HOME", str(home))
    return str(home)
