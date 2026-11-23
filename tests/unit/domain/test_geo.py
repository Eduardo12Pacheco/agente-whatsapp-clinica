"""Tests for haversine distance and nearest-branch selection."""

from __future__ import annotations

import pytest

from clinic_whatsapp_agent.domain.geo import haversine_km, nearest_branch
from clinic_whatsapp_agent.domain.models import Branch

URD = Branch("URD", "Urdesa", "Av. Ficticia 101", -2.1700, -79.9050)
SAM = Branch("SAM", "Samborondón", "Km 1.5 Vía Ficticia", -2.1320, -79.8680)
QUITO = (-0.1807, -78.4678)


def test_haversine_of_the_same_point_is_zero() -> None:
    assert haversine_km(-2.17, -79.905, -2.17, -79.905) == pytest.approx(0.0, abs=1e-9)


def test_haversine_matches_a_known_distance() -> None:
    distance = haversine_km(QUITO[0], QUITO[1], URD.lat, URD.lon)

    assert 260 < distance < 280


def test_haversine_is_symmetric() -> None:
    forward = haversine_km(QUITO[0], QUITO[1], URD.lat, URD.lon)
    backward = haversine_km(URD.lat, URD.lon, QUITO[0], QUITO[1])

    assert forward == pytest.approx(backward)


def test_nearest_branch_picks_urdesa() -> None:
    branch, distance = nearest_branch(-2.1705, -79.9040, [URD, SAM])

    assert branch.code == "URD"
    assert distance < 1


def test_nearest_branch_picks_samborondon() -> None:
    branch, distance = nearest_branch(-2.1330, -79.8690, [URD, SAM])

    assert branch.code == "SAM"
    assert distance < 1


def test_nearest_branch_from_quito_returns_a_positive_distance() -> None:
    branch, distance = nearest_branch(QUITO[0], QUITO[1], [URD, SAM])

    assert branch.code in {"URD", "SAM"}
    assert distance > 200


def test_nearest_branch_rejects_an_empty_catalog() -> None:
    with pytest.raises(ValueError, match="branches"):
        nearest_branch(0.0, 0.0, [])


@pytest.mark.parametrize("latitude", [-91.0, 91.0])
def test_haversine_rejects_invalid_latitudes(latitude: float) -> None:
    with pytest.raises(ValueError, match="latitude"):
        haversine_km(latitude, 0.0, 0.0, 0.0)


@pytest.mark.parametrize("longitude", [-181.0, 181.0])
def test_haversine_rejects_invalid_longitudes(longitude: float) -> None:
    with pytest.raises(ValueError, match="longitude"):
        haversine_km(0.0, longitude, 0.0, 0.0)
