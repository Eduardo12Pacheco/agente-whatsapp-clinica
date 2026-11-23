"""Tests for deterministic text normalisation and shingling."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.domain.text import (
    collapse_whitespace,
    digits_only,
    last9,
    normalize,
    tokenize,
    word_shingles,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  ¿A qué hora ABREN los sábados? ", "a que hora abren los sabados"),
        ("María José", "maria jose"),
        ("Cédula: 171-003-4065.", "cedula 171 003 4065"),
        ("Samborondón,   Plaza Demo", "samborondon plaza demo"),
        ("", ""),
    ],
)
def test_normalize_strips_accents_case_and_punctuation(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_normalize_is_idempotent() -> None:
    for text in ["¿A qué hora abren?", "María José", "  --  ", "Cédula 1710034065"]:
        once = normalize(text)

        assert normalize(once) == once


def test_tokenize_uses_the_normalised_form() -> None:
    assert tokenize("Limpieza dental, ¿cuánto cuesta?") == [
        "limpieza",
        "dental",
        "cuanto",
        "cuesta",
    ]
    assert tokenize("") == []


def test_word_shingles_returns_a_frozenset_of_consecutive_tokens() -> None:
    assert word_shingles("A B C D", 2) == frozenset({"a b", "b c", "c d"})
    assert word_shingles("A B", 2) == frozenset({"a b"})
    assert word_shingles("A B", 3) == frozenset()


def test_word_shingles_requires_a_positive_size() -> None:
    with pytest.raises(ValueError, match="n"):
        word_shingles("A B", 0)


def test_digits_only_extracts_identifier_digits() -> None:
    assert digits_only("+593 99 000-1001") == "593990001001"
    assert digits_only("cédula: 171-003-4065") == "1710034065"
    assert digits_only("no digits") == ""


def test_last9_normalises_phone_suffixes() -> None:
    assert last9("+593 99 000 1001") == "990001001"
    assert last9("0990001001") == "990001001"
    assert last9("123") == "123"


def test_collapse_whitespace_only_touches_whitespace() -> None:
    assert collapse_whitespace("  Hola   María\n\tquÉ  tal ") == "Hola María quÉ tal"
