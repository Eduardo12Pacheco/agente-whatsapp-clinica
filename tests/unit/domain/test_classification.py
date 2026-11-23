"""Tests for the P0-P4 data-classification value objects."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.domain.classification import Classified, DataClass, strip_to
from clinic_whatsapp_agent.domain.errors import DomainError, InvalidCedula


def test_data_class_is_ordered_from_public_to_secret() -> None:
    assert list(DataClass) == [
        DataClass.P0,
        DataClass.P1,
        DataClass.P2,
        DataClass.P3,
        DataClass.P4,
    ]
    assert DataClass.P0 < DataClass.P2 < DataClass.P4


def test_classified_wraps_value_and_level() -> None:
    field = Classified(value="María", cls=DataClass.P1)

    assert field.value == "María"
    assert field.cls is DataClass.P1
    assert field.is_visible_to(DataClass.P1)
    assert not field.is_visible_to(DataClass.P0)


def test_classified_rejects_a_non_data_class_level() -> None:
    with pytest.raises(TypeError, match="DataClass"):
        Classified(value="x", cls="P1")  # type: ignore[arg-type]


def test_strip_to_keeps_fields_at_or_below_clearance() -> None:
    fields = {
        "name": Classified("María", DataClass.P1),
        "phone": Classified("+593990001001", DataClass.P1),
        "appointment": Classified("2026-12-02T10:00", DataClass.P2),
        "allergy": Classified("penicilina", DataClass.P3),
    }

    assert strip_to(fields, DataClass.P0) == {}
    assert strip_to(fields, DataClass.P1) == {
        "name": "María",
        "phone": "+593990001001",
    }
    assert strip_to(fields, DataClass.P2) == {
        "name": "María",
        "phone": "+593990001001",
        "appointment": "2026-12-02T10:00",
    }
    assert strip_to(fields, DataClass.P4)["allergy"] == "penicilina"


def test_strip_to_preserves_insertion_order_and_does_not_mutate_input() -> None:
    fields = {
        "a": Classified(1, DataClass.P0),
        "b": Classified(2, DataClass.P3),
        "c": Classified(3, DataClass.P0),
    }

    result = strip_to(fields, DataClass.P0)

    assert list(result) == ["a", "c"]
    assert len(fields) == 3


def test_domain_error_subclasses_are_typed() -> None:
    error = InvalidCedula()

    assert isinstance(error, DomainError)
    assert "cédula" in str(error)
