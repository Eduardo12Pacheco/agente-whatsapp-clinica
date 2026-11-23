"""Deterministic text normalisation, tokenisation and shingling."""

from __future__ import annotations

import re
import unicodedata

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_NON_DIGIT = re.compile(r"[^0-9]")
_WHITESPACE = re.compile(r"\s+")


def strip_accents(text: str) -> str:
    """Return ``text`` with combining marks removed after NFKD decomposition."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalize(text: str) -> str:
    """Casefold, strip accents/punctuation and collapse whitespace (idempotent)."""
    folded = strip_accents(text).casefold()
    return " ".join(_TOKEN_PATTERN.findall(folded))


def tokenize(text: str) -> list[str]:
    """Return the normalised word tokens of ``text``."""
    return normalize(text).split()


def word_shingles(text: str, n: int) -> frozenset[str]:
    """Return the set of ``n``-word shingles of the normalised text."""
    if n <= 0:
        raise ValueError("n must be positive")

    tokens = tokenize(text)
    if len(tokens) < n:
        return frozenset()
    return frozenset(" ".join(tokens[index : index + n]) for index in range(len(tokens) - n + 1))


def digits_only(value: str) -> str:
    """Return only the decimal digits of ``value``."""
    return _NON_DIGIT.sub("", value)


def last9(phone: str) -> str:
    """Return the last nine digits of a phone number (the comparable suffix)."""
    digits = digits_only(phone)
    return digits[-9:]


def collapse_whitespace(text: str) -> str:
    """Collapse repeated whitespace without altering the remaining characters."""
    return _WHITESPACE.sub(" ", text).strip()
