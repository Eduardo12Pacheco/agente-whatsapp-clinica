"""Haversine distance and nearest-branch helpers."""

from __future__ import annotations

import math
from collections.abc import Sequence

from clinic_whatsapp_agent.domain.models import Branch

_EARTH_RADIUS_KM = 6371.0088
_LATITUDE_LIMIT = 90.0
_LONGITUDE_LIMIT = 180.0


def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not -_LATITUDE_LIMIT <= latitude <= _LATITUDE_LIMIT:
        raise ValueError(f"latitude out of range: {latitude}")
    if not -_LONGITUDE_LIMIT <= longitude <= _LONGITUDE_LIMIT:
        raise ValueError(f"longitude out of range: {longitude}")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance between two points in kilometres."""
    _validate_coordinates(lat1, lon1)
    _validate_coordinates(lat2, lon2)

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def nearest_branch(
    latitude: float,
    longitude: float,
    branches: Sequence[Branch],
) -> tuple[Branch, float]:
    """Return the closest branch and the approximate distance in kilometres."""
    if not branches:
        raise ValueError("branches must not be empty")

    distances = [
        (branch, haversine_km(latitude, longitude, branch.lat, branch.lon)) for branch in branches
    ]
    return min(distances, key=lambda item: item[1])
