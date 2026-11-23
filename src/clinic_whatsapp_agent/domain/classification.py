"""Field-level data classification P0-P4.

Every business value that can cross a trust boundary is wrapped in a
:class:`Classified` field. The policy layer only reveals fields whose level is
at or below the session clearance.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum


class DataClass(IntEnum):
    """Data-classification levels from public (P0) to secret (P4)."""

    P0 = 0
    P1 = 1
    P2 = 2
    P3 = 3
    P4 = 4


@dataclass(frozen=True, slots=True)
class Classified[T]:
    """A value together with its data-classification level."""

    value: T
    cls: DataClass

    def __post_init__(self) -> None:
        if not isinstance(self.cls, DataClass):
            raise TypeError(f"cls must be a DataClass, got {type(self.cls).__name__}")

    def is_visible_to(self, clearance: DataClass) -> bool:
        """Return whether a session with ``clearance`` may see this field."""
        return self.cls <= clearance


def strip_to(fields: Mapping[str, Classified[object]], clearance: DataClass) -> dict[str, object]:
    """Return the unwrapped fields visible at ``clearance``, preserving order."""
    return {name: field.value for name, field in fields.items() if field.is_visible_to(clearance)}
