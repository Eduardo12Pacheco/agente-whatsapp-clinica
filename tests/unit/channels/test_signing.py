"""HMAC signing vectors shared with the Node sidecar (D21/S41)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.channels.signing import (
    canonical_string,
    load_shared_secret,
    sign,
    signature_header,
    verify,
)

_VECTORS = Path("contracts/webjs/signing-vectors.json")


def _vectors() -> dict[str, object]:
    return json.loads(_VECTORS.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["sidecar_status", "sidecar_send", "inbound_webhook"])
def test_plan_signing_vectors_match(name: str) -> None:
    payload = _vectors()
    secret = str(payload["secret"])
    vector = next(item for item in payload["vectors"] if item["name"] == name)  # type: ignore[index]
    expected = sign(
        secret,
        str(vector["method"]),
        str(vector["path"]),
        str(vector["body"]),
        int(vector["timestamp"]),
    )
    assert expected == vector["signature"]
    assert (
        signature_header(
            secret,
            str(vector["method"]),
            str(vector["path"]),
            str(vector["body"]),
            int(vector["timestamp"]),
        )
        == f"v1={vector['signature']}"
    )


@pytest.mark.parametrize("name", ["sidecar_status", "sidecar_send", "inbound_webhook"])
def test_plan_signing_vectors_verify(name: str) -> None:
    payload = _vectors()
    secret = str(payload["secret"])
    vector = next(item for item in payload["vectors"] if item["name"] == name)  # type: ignore[index]
    timestamp = int(vector["timestamp"])
    assert verify(
        secret,
        str(vector["method"]),
        str(vector["path"]),
        str(vector["body"]),
        timestamp,
        f"v1={vector['signature']}",
        now=timestamp,
    )
    assert canonical_string(
        str(vector["method"]), str(vector["path"]), str(vector["body"]), timestamp
    ).startswith(f"v1\n{timestamp}\n")


def test_verify_rejects_tampering_stale_timestamps_and_wrong_secret() -> None:
    body = b'{"chat_id":"593990001001@c.us","text":"hola"}'
    timestamp = 1_700_000_000
    good = sign("test-secret", "POST", "/v1/messages", body, timestamp)
    assert verify("test-secret", "POST", "/v1/messages", body, timestamp, good, now=timestamp)
    assert not verify(
        "test-secret", "POST", "/v1/messages", body + b" ", timestamp, good, now=timestamp
    )
    assert not verify(
        "test-secret", "POST", "/v1/messages", body, timestamp, good, now=timestamp + 301
    )
    assert not verify(
        "test-secret", "POST", "/v1/messages", body, timestamp, good, now=timestamp - 301
    )
    assert not verify("other-secret", "POST", "/v1/messages", body, timestamp, good, now=timestamp)
    assert not verify(
        "test-secret", "POST", "/v1/messages", body, timestamp, "v1=deadbeef", now=timestamp
    )


def test_generated_secret_is_0600_and_reused(tmp_path: Path) -> None:
    key = tmp_path / "whatsapp" / "hmac.key"
    first = load_shared_secret(configured=None, key_path=key)
    second = load_shared_secret(configured=None, key_path=key)
    assert first == second
    assert len(first) == 64
    if os.name == "posix":
        assert stat.S_IMODE(key.stat().st_mode) == 0o600
    assert load_shared_secret(configured="configured", key_path=key) == "configured"
