"""HMAC-SHA256 request signing shared with the Node sidecar (D21/S41).

Canonical string: ``"v1\\n" + timestamp + "\\n" + METHOD + "\\n" +
path_with_query + "\\n" + sha256_hex(raw_body)``. The signature is the hex
HMAC-SHA256 of that string under the shared secret; callers send it as
``X-Clinic-Signature: v1=<hex>`` with ``X-Clinic-Timestamp`` in unix seconds.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Any

__all__ = [
    "MAX_SKEW_SECONDS",
    "canonical_string",
    "load_shared_secret",
    "sign",
    "signature_header",
    "verify",
]

MAX_SKEW_SECONDS = 300


def _body_bytes(body: str | bytes) -> bytes:
    return body.encode("utf-8") if isinstance(body, str) else bytes(body)


def canonical_string(method: str, path_with_query: str, body: str | bytes, timestamp: int) -> str:
    """Build the exact string signed by both the sidecar and Python."""
    digest = hashlib.sha256(_body_bytes(body)).hexdigest()
    return f"v1\n{timestamp}\n{method.upper()}\n{path_with_query}\n{digest}"


def sign(secret: str, method: str, path_with_query: str, body: str | bytes, timestamp: int) -> str:
    """Return the hex HMAC-SHA256 signature for one request."""
    canonical = canonical_string(method, path_with_query, body, timestamp)
    return hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def signature_header(
    secret: str, method: str, path_with_query: str, body: str | bytes, timestamp: int
) -> str:
    """Return the ``v1=<hex>`` header value."""
    return f"v1={sign(secret, method, path_with_query, body, timestamp)}"


def verify(  # noqa: PLR0913, PLR0917 - explicit request signature
    secret: str,
    method: str,
    path_with_query: str,
    body: str | bytes,
    timestamp: int | str,
    signature: str,
    *,
    now: int,
    max_skew: int = MAX_SKEW_SECONDS,
) -> bool:
    """Constant-time verification, including the +/-300 s freshness window."""
    try:
        stamp = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs(now - stamp) > max_skew:
        return False
    candidate = signature.strip()
    if candidate.startswith("v1="):
        candidate = candidate[3:]
    expected = sign(secret, method, path_with_query, body, stamp)
    return hmac.compare_digest(expected, candidate)


def load_shared_secret(*, configured: str | None, key_path: Path) -> str:
    """Return the configured secret or the persisted/generated 0600 key file."""
    if configured:
        return configured
    target = Path(key_path)
    if target.is_file():
        value = target.read_text(encoding="utf-8").strip()
        if value:
            return value
    target.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, generated.encode("utf-8"))
    finally:
        os.close(descriptor)
    os.chmod(target, 0o600)
    return generated


def json_body(payload: Any) -> str:  # pragma: no cover - convenience for callers
    """Serialise a payload with the sidecar's compact JSON convention."""
    import json  # noqa: PLC0415 - narrow helper

    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
