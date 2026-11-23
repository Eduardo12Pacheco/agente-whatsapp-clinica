"""Password, token and constant-time helpers for the local API (D24/S55)."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

__all__ = [
    "constant_time_equal",
    "hash_password",
    "new_csrf_token",
    "new_session_token",
    "token_hash",
    "verify_password",
]

_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with argon2id and the library's recommended parameters."""
    if not password:
        raise ValueError("password must not be empty")
    return _HASHER.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Verify a password against an argon2id hash, returning ``False`` on any mismatch."""
    try:
        return _HASHER.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    """Return a 32-byte URL-safe session token (only its hash is stored)."""
    return secrets.token_urlsafe(32)


def new_csrf_token() -> str:
    """Return a session-bound URL-safe CSRF token."""
    return secrets.token_urlsafe(24)


def token_hash(token: str) -> str:
    """Return the SHA-256 hex digest used as the sessions primary key."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equal(left: str, right: str) -> bool:
    """Compare two strings without leaking their contents through timing."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
