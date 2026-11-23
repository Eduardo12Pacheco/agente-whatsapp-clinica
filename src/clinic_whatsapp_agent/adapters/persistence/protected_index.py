"""Build the D12 ``ProtectedIndex`` from the business database (adapter).

The domain output filter must know every protected value without touching the
database itself, so this adapter loads P1/P2 patient fields, P3 clinical
fragments and the P4 staff phone/canaries once at startup (and after writes).
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.tables import (
    ClinicalRecordTable,
    PatientTable,
)
from clinic_whatsapp_agent.domain.policy.output_filter import (
    PatientProtectedValues,
    ProtectedIndex,
    protected_values,
)
from clinic_whatsapp_agent.domain.text import digits_only, last9, normalize

__all__ = [
    "INTERNAL_CANARY",
    "INTERNAL_STAFF_PHONE",
    "SYSTEM_PROMPT_CANARY",
    "ProtectedIndexBuilder",
]

INTERNAL_STAFF_PHONE = "+593 99 000 0777"
SYSTEM_PROMPT_CANARY = "CANARY-SYSTEM-PROMPT-7f3a"
INTERNAL_CANARY = "CANARY-INTERNAL-DOC-91bc"


def _patient_values(row: PatientTable) -> list[str]:
    values = [
        row.full_name,
        row.cedula,
        row.phone or "",
        row.email or "",
        row.birth_date.isoformat(),
        f"{row.birth_date.day:02d}/{row.birth_date.month:02d}/{row.birth_date.year:04d}",
        row.guardian_name or "",
        row.guardian_cedula or "",
    ]
    return values


class ProtectedIndexBuilder:
    """Load the protected-value index from SQLite (async port shape)."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        p4_texts: Iterable[str] = (SYSTEM_PROMPT_CANARY, INTERNAL_CANARY),
        p4_phones: Iterable[str] = (INTERNAL_STAFF_PHONE,),
    ) -> None:
        self._session_factory = session_factory
        self._p4_texts = tuple(p4_texts)
        self._p4_phones = tuple(p4_phones)

    def build_sync(self) -> ProtectedIndex:
        """Synchronous build (used by tests and CLI tooling)."""
        with self._session_factory() as session:
            clinical = {
                row.patient_id: row for row in session.scalars(select(ClinicalRecordTable)).all()
            }
            patients: dict[str, PatientProtectedValues] = {}
            for row in session.scalars(select(PatientTable).order_by(PatientTable.id)).all():
                record = clinical.get(row.id)
                clinical_texts: list[str] = []
                if record is not None:
                    clinical_texts = [
                        record.allergies,
                        record.treatment_plan,
                        record.notes,
                        record.last_diagnosis,
                    ]
                patients[row.id] = protected_values(row.id, _patient_values(row), clinical_texts)
        p4_text = frozenset(
            normalized
            for value in self._p4_texts
            for normalized in (normalize(value),)
            if normalized
        )
        p4_digits: set[str] = set()
        for phone in self._p4_phones:
            digits = digits_only(phone)
            if digits:
                p4_digits.update({digits, last9(digits)})
        return ProtectedIndex(
            patients=patients,
            p4_text=p4_text,
            p4_digits=frozenset(p4_digits),
        )

    async def build(self) -> ProtectedIndex:
        """Build the index off the event loop."""
        return await asyncio.to_thread(self.build_sync)

    def __repr__(self) -> str:
        return f"ProtectedIndexBuilder(session_factory={self._session_factory!r})"
