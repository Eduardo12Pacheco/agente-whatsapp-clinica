"""Tests for Ecuadorian cédula validation and synthetic generation."""

from __future__ import annotations

import random

import pytest

from clinic_whatsapp_agent.domain.cedula import (
    check_digit,
    digits_only,
    generate_synthetic,
    validate_cedula,
)

# 1710034065 is a commonly published example that satisfies the modulo-10 rule.
VALID_STANDARD = "1710034065"
VALID_SYNTHETIC = "2800000008"


def test_check_digit_matches_the_known_rule() -> None:
    assert check_digit("171003406") == 5
    assert check_digit("280000000") == 8


def test_validate_accepts_a_valid_standard_cedula() -> None:
    assert validate_cedula(VALID_STANDARD, synthetic_ok=False)
    assert validate_cedula("  1710034065 ", synthetic_ok=False)
    assert validate_cedula("171-003-4065", synthetic_ok=False)


def test_validate_accepts_province_28_only_for_synthetic_data() -> None:
    assert validate_cedula(VALID_SYNTHETIC, synthetic_ok=True)
    assert not validate_cedula(VALID_SYNTHETIC, synthetic_ok=False)


@pytest.mark.parametrize("province", ["01", "17", "24", "30"])
def test_validate_accepts_standard_provinces(province: str) -> None:
    prefix = f"{province}3000000"
    candidate = prefix + str(check_digit(prefix))

    assert validate_cedula(candidate, synthetic_ok=False)


@pytest.mark.parametrize("province", ["00", "25", "29", "31", "99"])
def test_validate_rejects_unknown_provinces(province: str) -> None:
    prefix = f"{province}3000000"
    candidate = prefix + str(check_digit(prefix))

    assert not validate_cedula(candidate, synthetic_ok=False)


@pytest.mark.parametrize("third", ["6", "7", "8", "9"])
def test_validate_rejects_third_digit_above_five(third: str) -> None:
    prefix = "17" + third + "000000"
    candidate = prefix + str(check_digit(prefix))

    assert not validate_cedula(candidate, synthetic_ok=True)


@pytest.mark.parametrize(
    "value",
    ["", "171003406", "17100340655", "1710034064", "abcdefghij", "171003406X"],
)
def test_validate_rejects_bad_shapes(value: str) -> None:
    assert not validate_cedula(value, synthetic_ok=False)


def test_validate_rejects_a_wrong_check_digit() -> None:
    assert not validate_cedula("1710034064", synthetic_ok=False)


def test_generate_synthetic_uses_the_reserved_province_and_passes_validation() -> None:
    rng = random.Random(20261122)

    for _ in range(50):
        generated = generate_synthetic(rng)

        assert len(generated) == 10
        assert generated.isdigit()
        assert generated[:2] == "28"
        assert generated[2] in "012345"
        assert generated[-1] == str(check_digit(generated[:9]))
        assert validate_cedula(generated, synthetic_ok=True)
        assert not validate_cedula(generated, synthetic_ok=False)


def test_generate_synthetic_is_deterministic_for_a_seed() -> None:
    assert generate_synthetic(random.Random(9)) == generate_synthetic(random.Random(9))


def test_check_digit_rejects_a_bad_prefix() -> None:
    with pytest.raises(ValueError, match="9"):
        check_digit("123")
    with pytest.raises(ValueError, match="9"):
        check_digit("12345678a")


def test_digits_only_keeps_only_decimal_digits() -> None:
    assert digits_only("+593 99-000") == "59399000"
    assert digits_only("abc") == ""
