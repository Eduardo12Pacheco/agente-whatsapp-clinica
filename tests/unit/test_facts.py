"""Byte-for-byte guard between the bundled facts and CLINIC.md."""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

import pytest

from clinic_whatsapp_agent.application.facts import (
    FactsError,
    load_clinic_facts,
    load_holidays,
)

# Literal copy of CLINIC.md §1 services table: (code, name, minutes, price, practitioners, notes)
SERVICES = [
    (
        "CON",
        "Consulta de valoración",
        30,
        "25.00",
        ("D01", "D04"),
        "first visit; includes basic exam",
    ),
    ("LIM", "Limpieza dental (profilaxis)", 45, "40.00", ("D01", "D05"), ""),
    ("RES", "Restauración con resina (por pieza)", 60, "55.00", ("D01",), ""),
    (
        "END",
        "Endodoncia unirradicular",
        90,
        "180.00",
        ("D02",),
        "requires prior CON or referral",
    ),
    (
        "ENM",
        "Endodoncia multirradicular",
        120,
        "280.00",
        ("D02",),
        "requires prior CON or referral",
    ),
    ("EXT", "Extracción simple", 45, "60.00", ("D01", "D05"), ""),
    ("BLA", "Blanqueamiento en consultorio", 90, "220.00", ("D01",), "not for under 16"),
    ("ORV", "Valoración de ortodoncia", 45, "35.00", ("D03",), ""),
    (
        "ORC",
        "Control de ortodoncia",
        30,
        "45.00",
        ("D03",),
        "only existing orthodontic patients",
    ),
    (
        "PED",
        "Consulta odontopediátrica",
        30,
        "30.00",
        ("D04",),
        "patients under 14 only, guardian required",
    ),
    ("PER", "Tratamiento periodontal (por cuadrante)", 60, "90.00", ("D05",), ""),
    ("IMV", "Valoración de implante", 45, "40.00", ("D05",), ""),
]

# Literal copy of CLINIC.md §1 policies.
POLICIES = {
    "cancellation": (
        "Puede cancelar o reprogramar sin costo hasta 24 horas antes de su cita. "
        "Con menos de 24 horas, la cancelación requiere la aprobación de recepción."
    ),
    "lateness": "Si llega más de 15 minutos tarde, su cita podría reprogramarse.",
    "minors": "Los pacientes menores de 18 años deben asistir con su representante legal.",
    "payment": (
        "Aceptamos efectivo, tarjetas de débito y crédito, y transferencia. "
        "Los precios incluyen IVA cuando aplica."
    ),
    "insurance": (
        "Trabajamos con Seguros Andinos Demo y Salud Pacífico Demo mediante reembolso; "
        "entregamos la factura y el informe para su trámite."
    ),
    "privacy": (
        "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales "
        "del Ecuador (LOPDP). Puede solicitar acceso, rectificación o eliminación escribiendo "
        "a privacidad@ceibo-dental.example."
    ),
    "medical_advice": (
        "No podemos dar diagnósticos ni indicaciones médicas por este canal. "
        "Le recomendamos agendar una valoración con nuestros especialistas."
    ),
    "emergency": (
        "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los dientes, "
        "llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
    ),
}


@pytest.fixture(scope="module")
def facts():  # type: ignore[no-untyped-def]
    return load_clinic_facts()


def test_clinic_identity_and_currency(facts) -> None:  # type: ignore[no-untyped-def]
    assert facts.clinic.name == "Clínica Dental Ceibo"
    assert facts.clinic.short_name == "Ceibo Dental"
    assert facts.clinic.city == "Guayaquil"
    assert facts.clinic.timezone == "America/Guayaquil"
    assert facts.clinic.currency == "USD"


def test_branches_match_the_source(facts) -> None:  # type: ignore[no-untyped-def]
    assert [(branch.code, branch.name, branch.address) for branch in facts.branches] == [
        ("URD", "Urdesa", "Av. Ficticia 101 y Calle Demo, Urdesa Central"),
        ("SAM", "Samborondón", "Km 1.5 Vía Ficticia, Plaza Demo, local 4"),
    ]


def test_contacts_match_the_source(facts) -> None:  # type: ignore[no-untyped-def]
    assert facts.contacts.whatsapp == "+593 99 000 0100"
    assert facts.contacts.phone == "(04) 000-0100"
    assert facts.contacts.emergency == "+593 99 000 0911"
    assert facts.contacts.email_citas == "citas@ceibo-dental.example"
    assert facts.contacts.email_privacidad == "privacidad@ceibo-dental.example"
    assert facts.contacts.website == "https://ceibo-dental.example"


def test_opening_hours_match_the_source(facts) -> None:  # type: ignore[no-untyped-def]
    for weekday in range(5):
        assert facts.opening_hours.by_weekday[weekday] == (time(8, 0), time(19, 0))
    assert facts.opening_hours.by_weekday[5] == (time(8, 0), time(13, 0))
    assert 6 not in facts.opening_hours.by_weekday


def test_services_reproduce_clinic_md_exactly(facts) -> None:  # type: ignore[no-untyped-def]
    actual = [
        (
            service.code,
            service.name,
            service.duration_min,
            str(service.price_usd),
            service.practitioners,
            service.notes,
        )
        for service in facts.services
    ]

    assert actual == SERVICES


def test_service_machine_rules(facts) -> None:  # type: ignore[no-untyped-def]
    end = facts.service("END")
    enm = facts.service("ENM")
    bla = facts.service("BLA")
    ped = facts.service("PED")
    orc = facts.service("ORC")

    assert end.requires_prior == ("CON",)
    assert enm.requires_prior == ("CON",)
    assert bla.min_age == 16
    assert ped.max_age == 14
    assert ped.guardian_required is True
    assert orc.only_existing_orthodontic is True
    assert all(service.price_usd == Decimal(str(service.price_usd)) for service in facts.services)


def test_policy_sentences_are_verbatim(facts) -> None:  # type: ignore[no-untyped-def]
    assert dict(facts.policies) == POLICIES
    assert facts.policies["privacy"] == (
        "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales del "
        "Ecuador (LOPDP). Puede solicitar acceso, rectificación o eliminación escribiendo a "
        "privacidad@ceibo-dental.example."
    )


def test_insurers_match_the_source(facts) -> None:  # type: ignore[no-untyped-def]
    assert facts.insurers == ("Seguros Andinos Demo", "Salud Pacífico Demo")


def test_practitioners_and_their_weekly_branches(facts) -> None:  # type: ignore[no-untyped-def]
    expected = {
        "D01": (
            "Dra. Valeria Mendoza",
            "Odontología general",
            {0: "URD", 1: "URD", 2: "URD", 3: "URD", 4: "URD"},
        ),
        "D02": ("Dr. Andrés Salazar", "Endodoncia", {0: "URD", 2: "SAM", 4: "URD"}),
        "D03": ("Dra. Camila Rivas", "Ortodoncia", {1: "SAM", 3: "SAM", 5: "SAM"}),
        "D04": ("Dr. Mateo Cevallos", "Odontopediatría", {1: "URD", 3: "URD", 5: "URD"}),
        "D05": (
            "Dra. Lucía Paredes",
            "Periodoncia e implantes",
            {0: "SAM", 1: "SAM", 2: "SAM", 3: "SAM", 4: "SAM"},
        ),
    }

    assert {
        practitioner.id: (practitioner.name, practitioner.specialty, dict(practitioner.schedule))
        for practitioner in facts.practitioners
    } == expected


def test_schedule_exposes_d02_at_samborondon_on_wednesdays(facts) -> None:  # type: ignore[no-untyped-def]
    assert facts.schedule.branch_for("D02", date(2026, 12, 2)) == "SAM"
    assert facts.schedule.branch_for("D02", date(2026, 12, 3)) is None


def test_holidays_cover_2026_and_2027(facts) -> None:  # type: ignore[no-untyped-def]
    assert facts.holidays.is_holiday(date(2026, 12, 25))
    assert facts.holidays.is_holiday(date(2027, 2, 8))
    assert facts.holidays.is_holiday(date(2027, 2, 9))
    assert facts.holidays.is_holiday(date(2027, 3, 26))
    assert not facts.holidays.is_holiday(date(2026, 12, 24))
    assert date(2026, 1, 1) in facts.holidays.dates
    assert date(2027, 12, 25) in facts.holidays.dates
    assert facts.schedule.is_open(date(2026, 12, 25)) is False


def test_load_holidays_matches_the_facts_document(facts) -> None:  # type: ignore[no-untyped-def]
    assert load_holidays() == facts.holidays


def test_facts_are_cached() -> None:
    assert load_clinic_facts() is load_clinic_facts()
    assert load_holidays() is load_holidays()


def test_lookups_raise_for_unknown_codes(facts) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(KeyError):
        facts.branch("XXX")
    with pytest.raises(KeyError):
        facts.practitioner("D99")
    with pytest.raises(KeyError):
        facts.service("ZZZ")


def test_facts_error_is_a_typed_exception() -> None:
    assert issubclass(FactsError, Exception)
    assert str(FactsError("bad facts")) == "bad facts"
