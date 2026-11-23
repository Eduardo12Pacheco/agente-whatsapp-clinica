"""Tool results with field-level classification tags (S15/S19).

Handlers return a :class:`TaggedResult`; the policy gate strips every field above
the session clearance before the model ever sees the payload.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from clinic_whatsapp_agent.domain.classification import DataClass

__all__ = ["TaggedResult"]


@dataclass(frozen=True, slots=True)
class TaggedResult:
    """A JSON payload whose top-level fields carry their data class."""

    values: Mapping[str, Any]
    classifications: Mapping[str, DataClass]

    def __post_init__(self) -> None:
        missing = sorted(set(self.values) - set(self.classifications))
        if missing:
            raise ValueError(f"missing classification for fields: {missing}")
        unknown = sorted(set(self.classifications) - set(self.values))
        if unknown:
            raise ValueError(f"unknown classification keys: {unknown}")

    def strip_to(self, clearance: DataClass) -> dict[str, Any]:
        """Return the fields visible at ``clearance`` (P3/P4 only above P2)."""
        return {
            name: value
            for name, value in self.values.items()
            if self.classifications[name] <= clearance
        }

    @property
    def max_class(self) -> DataClass:
        """Return the highest classification carried by any field."""
        if not self.classifications:
            return DataClass.P0
        return max(self.classifications.values())
