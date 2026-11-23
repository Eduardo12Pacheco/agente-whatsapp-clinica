"""Patient registration through repositories (S7).

``register_patient`` is only reachable after the deterministic consent turn; the
gate injects the consent timestamp, so this service never trusts model-provided
consent data.
"""

from __future__ import annotations

from datetime import date, datetime

from clinic_whatsapp_agent.application.ports import PatientRepository
from clinic_whatsapp_agent.domain.models import Patient

__all__ = ["PatientsService"]


class PatientsService:
    """Create synthetic patient rows after an explicit LOPDP consent."""

    def __init__(self, patients: PatientRepository, *, default_branch: str = "URD") -> None:
        self._patients = patients
        self._default_branch = default_branch

    async def register(  # noqa: PLR0913 - explicit registration fields
        self,
        *,
        full_name: str,
        cedula: str,
        birth_date: date,
        phone: str | None,
        email: str | None,
        guardian_name: str | None,
        guardian_cedula: str | None,
        consent_at: datetime,
        now: datetime,
    ) -> Patient:
        """Insert a new patient with the consent proof and return it."""
        patient_id = await self._next_patient_id()
        patient = Patient(
            id=patient_id,
            full_name=full_name.strip(),
            cedula=cedula.strip(),
            birth_date=birth_date,
            sex="",
            phone=(phone or "").strip(),
            email=(email or "").strip(),
            preferred_branch=self._default_branch,
            guardian_name=guardian_name.strip() if guardian_name else None,
            guardian_cedula=guardian_cedula.strip() if guardian_cedula else None,
            consent_lopdp_at=consent_at,
            reminder_opt_in=True,
        )
        return await self._patients.add(patient, now=now)

    async def _next_patient_id(self) -> str:
        for number in range(1, 10_000):
            candidate = f"P{number:04d}"
            if await self._patients.get(candidate) is None:
                return candidate
        raise RuntimeError("patient id space exhausted")  # pragma: no cover - defensive
