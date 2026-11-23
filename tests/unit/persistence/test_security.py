"""Password hashing and session-token helpers for the local API (S55)."""

from __future__ import annotations

from clinic_whatsapp_agent.adapters.api.security import (
    constant_time_equal,
    hash_password,
    new_csrf_token,
    new_session_token,
    token_hash,
    verify_password,
)


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password("correct horse battery staple")

    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False
    assert verify_password("correct horse battery staple", "not-a-hash") is False


def test_each_password_hash_uses_a_fresh_salt() -> None:
    assert hash_password("same-password") != hash_password("same-password")


def test_session_tokens_are_random_and_hashed_deterministically() -> None:
    first = new_session_token()
    second = new_session_token()

    assert first != second
    assert len(first) >= 40
    assert token_hash(first) == token_hash(first)
    assert len(token_hash(first)) == 64
    assert token_hash(first) != first
    assert new_csrf_token() != new_csrf_token()


def test_constant_time_equal_compares_exactly() -> None:
    assert constant_time_equal("abc", "abc") is True
    assert constant_time_equal("abc", "abd") is False
    assert constant_time_equal("abc", "abcd") is False
