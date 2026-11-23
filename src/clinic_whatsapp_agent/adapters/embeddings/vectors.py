"""Small vector helpers shared by the embeddings adapters."""

from __future__ import annotations

import math
from collections.abc import Sequence

__all__ = ["l2_normalise"]


def l2_normalise(vector: Sequence[float]) -> list[float]:
    """Return the L2-normalised copy of ``vector`` (zeros stay zeros)."""
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return [0.0 for _ in vector]
    return [value / norm for value in vector]
