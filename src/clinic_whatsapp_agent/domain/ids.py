"""Time-ordered, prefixed identifiers (ULID-like Crockford base32)."""

from __future__ import annotations

import random
import re
from datetime import datetime

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_PREFIX_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_MAX_TIMESTAMP_MS = (1 << 48) - 1


def _encode(value: int, length: int) -> str:
    """Encode ``value`` as exactly ``length`` Crockford base32 characters."""
    chars = ["0"] * length
    for index in range(length - 1, -1, -1):
        chars[index] = _CROCKFORD[value & 0x1F]
        value >>= 5
    return "".join(chars)


def new_id(prefix: str, now: datetime, rng: random.Random) -> str:
    """Return ``<prefix>_<26-char ULID>`` ordered by ``now``.

    The first ten characters encode the UTC millisecond timestamp, the last
    sixteen encode 80 random bits drawn from ``rng`` so the result is
    deterministic in tests and still collision-resistant in production.
    """
    if not _PREFIX_PATTERN.match(prefix):
        raise ValueError(f"invalid id prefix {prefix!r}: expected [a-z][a-z0-9_]*")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("new_id requires a timezone-aware datetime")

    timestamp_ms = int(now.timestamp() * 1000)
    if timestamp_ms < 0 or timestamp_ms > _MAX_TIMESTAMP_MS:
        raise ValueError("timestamp out of the 48-bit ULID range")

    random_bits = rng.getrandbits(80)
    return f"{prefix}_{_encode(timestamp_ms, 10)}{_encode(random_bits, 16)}"
