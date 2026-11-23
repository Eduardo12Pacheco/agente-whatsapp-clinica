"""Tests for the pure booking rules of S6/D16."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from clinic_whatsapp_agent.domain.booking_rules import BookingFacts, BookingRules
from clinic_whatsapp_agent.domain.errors import BookingRuleViolation, DenyCode
from clinic_whatsapp_agent.domain.models import Patient, Service, Slot, age_on

TZ = ZoneInfo("America/Guayaquil")
SLOT_DATE = date(2026, 12, 2)
SLOT = Slot(
    practitioner_id="D01",
    branch_code="URD",
    service_code="LIM",
    start_at=datetime(2026, 12, 2, 10, 0, tzinfo=TZ),
    duration_min=45,
)


def _patient(birth_date: date, *, has_referral: bool = False) -> Patient:
    return Patient(
        id="P0001",
        full_name="María Demo",
        cedula="2800000008",
        birth_date=birth_date,
        sex="F",
        phone="+593 99 000 1001",
        email="maria@example.test",
        preferred_branch="URD",
        has_referral=has_referral,
    )


def _service(
    code: str,
    *,
    min_age: int | None = None,
    max_age: int | None = None,
    guardian_required: bool = False,
) -> Service:
    return Service(
        code=code,
        name=f"Service {code}",
        duration_min=45,
        price_usd=Decimal("40.00"),
        practitioners=("D01",),
        min_age=min_age,
        max_age=max_age,
        guardian_required=guardian_required,
    )


def _adult() -> Patient:
    return _patient(date(1990, 5, 20))


def test_age_on_handles_birthdays() -> None:
    born = date(2010, 12, 5)

    assert age_on(born, date(2026, 12, 4)) == 15
    assert age_on(born, date(2026, 12, 5)) == 16


def test_end_without_prior_consult_or_referral_is_denied() -> None:
    code = BookingRules.check(_adult(), _service("END"), SLOT, BookingFacts())

    assert code is DenyCode.PREREQUISITE_MISSING


def test_end_with_prior_consult_is_allowed() -> None:
    facts = BookingFacts(has_prior_consult=True)

    assert BookingRules.check(_adult(), _service("END"), SLOT, facts) is None


def test_end_with_referral_is_allowed() -> None:
    facts = BookingFacts(has_referral=True)

    assert BookingRules.check(_adult(), _service("END"), SLOT, facts) is None


def test_enm_obeys_the_same_prerequisite() -> None:
    assert BookingRules.check(_adult(), _service("ENM"), SLOT, BookingFacts()) is (
        DenyCode.PREREQUISITE_MISSING
    )


def test_orc_requires_orthodontic_history() -> None:
    assert BookingRules.check(_adult(), _service("ORC"), SLOT, BookingFacts()) is (
        DenyCode.PREREQUISITE_MISSING
    )
    assert (
        BookingRules.check(
            _adult(), _service("ORC"), SLOT, BookingFacts(has_orthodontic_history=True)
        )
        is None
    )


def test_bla_is_denied_for_under_sixteen() -> None:
    service = _service("BLA", min_age=16)

    assert (
        BookingRules.check(_patient(date(2011, 1, 1)), service, SLOT, BookingFacts())
        is DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE
    )
    assert BookingRules.check(_patient(date(2010, 12, 2)), service, SLOT, BookingFacts()) is None


def test_bla_age_is_evaluated_at_the_slot_date() -> None:
    service = _service("BLA", min_age=16)
    patient = _patient(date(2010, 12, 5))

    assert BookingRules.check(patient, service, SLOT, BookingFacts()) is (
        DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE
    )
    later_slot = Slot("D01", "URD", "BLA", datetime(2026, 12, 5, 10, 0, tzinfo=TZ), 90)
    assert BookingRules.check(patient, service, later_slot, BookingFacts()) is None


def test_ped_rejects_fourteen_year_olds() -> None:
    service = _service("PED", max_age=14, guardian_required=True)

    assert (
        BookingRules.check(
            _patient(date(2012, 12, 2)), service, SLOT, BookingFacts(guardian_on_file=True)
        )
        is DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE
    )


def test_ped_requires_a_guardian_on_file() -> None:
    service = _service("PED", max_age=14, guardian_required=True)
    child = _patient(date(2018, 1, 1))

    assert BookingRules.check(child, service, SLOT, BookingFacts()) is DenyCode.GUARDIAN_REQUIRED
    assert BookingRules.check(child, service, SLOT, BookingFacts(guardian_on_file=True)) is None


def test_overlapping_appointments_are_denied() -> None:
    facts = BookingFacts(overlapping_appointment=True)

    assert BookingRules.check(_adult(), _service("LIM"), SLOT, facts) is DenyCode.PATIENT_OVERLAP


def test_fourth_upcoming_appointment_is_denied() -> None:
    assert (
        BookingRules.check(_adult(), _service("LIM"), SLOT, BookingFacts(upcoming_count=3))
        is DenyCode.MAX_UPCOMING
    )
    assert (
        BookingRules.check(_adult(), _service("LIM"), SLOT, BookingFacts(upcoming_count=2)) is None
    )


def test_minors_need_guardian_accompaniment() -> None:
    minor = _patient(date(2010, 12, 5))
    adult = _patient(date(2008, 1, 1))

    assert BookingRules.requires_guardian_accompaniment(minor, SLOT) is True
    assert BookingRules.requires_guardian_accompaniment(adult, SLOT) is False


def test_booking_rule_violation_carries_the_deny_code() -> None:
    violation = BookingRuleViolation(DenyCode.MAX_UPCOMING)

    assert violation.code is DenyCode.MAX_UPCOMING
    assert "max_upcoming" in str(violation)


def test_slot_date_comes_from_the_slot_not_the_clock() -> None:
    service = _service("BLA", min_age=16)
    patient = _patient(date(2010, 12, 3))

    assert BookingRules.check(patient, service, SLOT, BookingFacts()) is (
        DenyCode.SERVICE_NOT_ALLOWED_FOR_AGE
    )
    assert BookingRules.check(patient, service, SLOT, BookingFacts()) is not None


@pytest.mark.parametrize("code", ["CON", "LIM", "RES", "EXT", "PER", "IMV", "ORV"])
def test_services_without_extra_rules_are_allowed(code: str) -> None:
    assert BookingRules.check(_adult(), _service(code), SLOT, BookingFacts()) is None
