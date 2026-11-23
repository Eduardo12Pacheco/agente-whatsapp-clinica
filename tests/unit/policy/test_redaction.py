"""PII redaction for logs and traces (D12/S26)."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_whatsapp_agent.domain.policy.redaction import redact_pii
from clinic_whatsapp_agent.domain.text import digits_only


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Cédula: 1710034065", "Cédula: 17******65"),
        ("Llame al +593 99 000 1001", "Llame al +593 *** *** 001"),
        ("Llame al 0990001001", "Llame al +593 *** *** 001"),
        ("Teléfono (04) 000-0100", "Teléfono (04) ***-100"),
        ("Correo maria.ortiz@paciente.example", "Correo m***@paciente.example"),
        (
            "Clave sk-abcdefghijklmnopqrstuvwxyz123456",
            "Clave [REDACTED_KEY]",
        ),
        ("Sin datos personales aquí", "Sin datos personales aquí"),
    ],
)
def test_redact_pii_masks_each_pattern(raw: str, expected: str) -> None:
    assert redact_pii(raw) == expected


def test_redaction_does_not_leave_a_complete_cedula_or_phone() -> None:
    text = "Cédula 1710034065, teléfono +593 99 000 1001, correo maria.ortiz@paciente.example"

    redacted = redact_pii(text)

    assert "1710034065" not in redacted
    assert digits_only("+593 99 000 1001") not in digits_only(redacted)
    assert "maria.ortiz@paciente.example" not in redacted


@st.composite
def _pii_document(draw: Any) -> tuple[str, str, str, str]:
    cedula = "17" + draw(st.text(alphabet="0123456789", min_size=8, max_size=8))
    phone = (
        "+593 99 "
        + draw(st.text(alphabet="0123456789", min_size=3, max_size=3))
        + " "
        + draw(st.text(alphabet="0123456789", min_size=4, max_size=4))
    )
    email = (
        draw(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=8))
        + "@paciente.example"
    )
    preamble = draw(st.text(max_size=40))
    return preamble, cedula, phone, email


@given(_pii_document())
def test_redaction_removes_every_generated_pii_pattern(
    document: tuple[str, str, str, str],
) -> None:
    preamble, cedula, phone, email = document
    raw = f"{preamble} {cedula} {phone} {email}"

    redacted = redact_pii(raw)

    assert cedula not in redacted
    assert digits_only(phone) not in digits_only(redacted)
    assert email not in redacted.casefold()
