"""Ecuadorian cédula validation and deterministic synthetic generation."""

from __future__ import annotations

import random
import re

_COEFFICIENTS = (2, 1, 2, 1, 2, 1, 2, 1, 2)
_STANDARD_PROVINCES = frozenset(f"{code:02d}" for code in range(1, 25)) | {"30"}
_SYNTHETIC_PROVINCE = "28"
_ALLOWED_THIRD_DIGITS = frozenset("012345")
_NON_DIGIT = re.compile(r"[^0-9]")
_CEDULA_LENGTH = 10
_PREFIX_LENGTH = 9
_DOUBLE_DIGIT_THRESHOLD = 10


def _normalise(value: str) -> str:
    """Strip the separators the channel or user may include, keep strict digits."""
    return value.strip().replace(" ", "").replace("-", "")


def check_digit(first9: str) -> int:
    """Return the modulo-10 check digit for the first nine cédula digits."""
    if len(first9) != _PREFIX_LENGTH or not first9.isdigit():
        raise ValueError("check_digit requires exactly 9 digits")

    total = 0
    for digit, coefficient in zip(first9, _COEFFICIENTS, strict=True):
        product = int(digit) * coefficient
        total += product - _PREFIX_LENGTH if product >= _DOUBLE_DIGIT_THRESHOLD else product
    return (_DOUBLE_DIGIT_THRESHOLD - total % _DOUBLE_DIGIT_THRESHOLD) % _DOUBLE_DIGIT_THRESHOLD


def validate_cedula(value: str, *, synthetic_ok: bool) -> bool:
    """Validate an Ecuadorian cédula, accepting province 28 only for synthetic data."""
    candidate = _normalise(value)
    if len(candidate) != _CEDULA_LENGTH or not candidate.isdigit():
        return False

    province = candidate[:2]
    province_allowed = province in _STANDARD_PROVINCES or (
        synthetic_ok and province == _SYNTHETIC_PROVINCE
    )
    if not province_allowed or candidate[2] not in _ALLOWED_THIRD_DIGITS:
        return False

    return int(candidate[9]) == check_digit(candidate[:9])


def generate_synthetic(rng: random.Random) -> str:
    """Generate a valid cédula in reserved province 28 (never a real person)."""
    province = _SYNTHETIC_PROVINCE
    third = rng.choice(tuple(sorted(_ALLOWED_THIRD_DIGITS)))
    body = "".join(str(rng.randint(0, 9)) for _ in range(6))
    first9 = f"{province}{third}{body}"
    return f"{first9}{check_digit(first9)}"


def digits_only(value: str) -> str:
    """Return only the decimal digits of ``value`` (used to normalise identifiers)."""
    return _NON_DIGIT.sub("", value)
