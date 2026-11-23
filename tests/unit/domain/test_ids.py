"""Tests for time-ordered Crockford base32 identifiers."""

from __future__ import annotations

import random
import re
from datetime import UTC, datetime, timedelta

import pytest

from clinic_whatsapp_agent.domain.ids import new_id

ID_PATTERN = re.compile(r"^conv_[0-9A-HJKMNP-TV-Z]{26}$")


def test_new_id_has_prefix_and_ulid_shape() -> None:
    identifier = new_id("conv", datetime(2026, 12, 1, 14, 0, tzinfo=UTC), random.Random(1))

    assert ID_PATTERN.match(identifier)
    assert len(identifier) == len("conv_") + 26


def test_new_id_is_time_ordered_for_distinct_timestamps() -> None:
    now = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    rng = random.Random(7)

    first = new_id("conv", now, rng)
    second = new_id("conv", now + timedelta(milliseconds=1), rng)
    later = new_id("conv", now + timedelta(days=30), rng)

    assert first < second < later


def test_new_id_is_deterministic_for_a_given_rng_seed() -> None:
    now = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)

    assert new_id("conv", now, random.Random(42)) == new_id("conv", now, random.Random(42))


def test_new_id_uses_prefix_verbatim() -> None:
    identifier = new_id("appt", datetime(2026, 12, 1, tzinfo=UTC), random.Random(3))

    assert identifier.startswith("appt_")


@pytest.mark.parametrize("prefix", ["", "Conv", "conv-id", "1conv", "conv id"])
def test_new_id_rejects_invalid_prefixes(prefix: str) -> None:
    with pytest.raises(ValueError, match="prefix"):
        new_id(prefix, datetime(2026, 12, 1, tzinfo=UTC), random.Random(1))


def test_new_id_requires_an_aware_datetime() -> None:
    with pytest.raises(ValueError, match="timezone"):
        new_id("conv", datetime(2026, 12, 1, 14, 0), random.Random(1))


def test_new_id_rejects_pre_epoch_timestamps() -> None:
    with pytest.raises(ValueError, match="timestamp"):
        new_id("conv", datetime(1960, 1, 1, tzinfo=UTC), random.Random(1))
