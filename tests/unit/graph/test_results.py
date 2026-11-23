"""Field-level classification on tool results (S15/S19)."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.application.graph.tools.results import TaggedResult
from clinic_whatsapp_agent.domain.classification import DataClass


def test_strip_keeps_fields_at_or_below_clearance() -> None:
    result = TaggedResult(
        values={
            "price_usd": "40.00",
            "first_name": "María",
            "appointments": [{"id": "appt_1"}],
        },
        classifications={
            "price_usd": DataClass.P0,
            "first_name": DataClass.P1,
            "appointments": DataClass.P2,
        },
    ).strip_to(DataClass.P0)
    assert result == {"price_usd": "40.00"}


def test_strip_verified_clearance_reveals_p1_and_p2_but_never_p3() -> None:
    tagged = TaggedResult(
        values={"price": "40.00", "name": "María", "clinical": "alergia"},
        classifications={
            "price": DataClass.P0,
            "name": DataClass.P1,
            "clinical": DataClass.P3,
        },
    )
    assert tagged.strip_to(DataClass.P2) == {"price": "40.00", "name": "María"}


def test_tagged_result_rejects_values_without_a_classification() -> None:
    with pytest.raises(ValueError, match="missing classification"):
        TaggedResult(values={"price": "40.00"}, classifications={})


def test_tagged_result_rejects_unknown_classification_keys() -> None:
    with pytest.raises(ValueError, match="unknown classification"):
        TaggedResult(
            values={"price": "40.00"},
            classifications={"price": DataClass.P0, "other": DataClass.P1},
        )
