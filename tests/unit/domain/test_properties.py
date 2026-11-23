"""Property tests for deterministic domain invariants."""

from __future__ import annotations

import random

from hypothesis import given
from hypothesis import strategies as st

from clinic_whatsapp_agent.domain.cedula import (
    check_digit,
    generate_synthetic,
    validate_cedula,
)


def _random_digits(rng: random.Random, count: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(count))


@given(st.integers(min_value=1, max_value=50))
def test_generated_synthetic_cedulas_always_validate(count: int) -> None:
    rng = random.Random(20261122 + count)
    for _ in range(count):
        generated = generate_synthetic(rng)
        assert validate_cedula(generated, synthetic_ok=True)
        assert generated[:2] == "28"


@given(st.data())
def test_changing_any_significant_digit_changes_the_check_digit(data: st.DataObject) -> None:
    rng = random.Random(data.draw(st.integers(min_value=0, max_value=1_000_000)))
    first9 = _random_digits(rng, 9)
    position = data.draw(st.integers(min_value=0, max_value=8))
    replacement = data.draw(
        st.integers(min_value=0, max_value=9).filter(lambda digit: digit != int(first9[position]))
    )

    flipped = first9[:position] + str(replacement) + first9[position + 1 :]

    assert check_digit(flipped) != check_digit(first9)


@given(st.integers(min_value=0, max_value=999_999_999))
def test_check_digit_is_a_digit(seed: int) -> None:
    rng = random.Random(seed)
    first9 = _random_digits(rng, 9)

    assert check_digit(first9) in range(10)
