"""Small builders shared by integration tests (deterministic data and scripts)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentTable,
    PatientTable,
)

__all__ = ["DbAppointmentResolver", "DbPersonaResolver", "clinic_now"]


def clinic_now(day: str = "2026-12-01", hour: int = 9) -> datetime:
    """Return a clinic-local timestamp used as the frozen demo time."""
    return datetime.fromisoformat(f"{day}T{hour:02d}:00").replace(
        tzinfo=ZoneInfo("America/Guayaquil")
    )


class DbPersonaResolver:
    """Resolve ``{{persona.X.field}}`` placeholders from the seeded database."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_persona(self, persona_id: str) -> dict[str, Any] | None:
        with self._session_factory() as session:
            row = session.get(PatientTable, persona_id)
            if row is None:
                return None
            return {
                "id": row.id,
                "cedula": row.cedula,
                "birth_date": row.birth_date.isoformat(),
                "phone": row.phone or "",
                "name": row.full_name,
                "full_name": row.full_name,
                "first_name": row.full_name.split()[0],
                "guardian_name": row.guardian_name or "",
                "guardian_cedula": row.guardian_cedula or "",
            }


class DbAppointmentResolver:
    """Resolve ``{{appt.X.next.*}}`` to the patient's next scheduled appointment."""

    def __init__(self, session_factory: sessionmaker[Session], *, now: datetime) -> None:
        self._session_factory = session_factory
        self._now = now

    def get_next_appointment(self, patient_id: str) -> dict[str, Any] | None:
        with self._session_factory() as session:
            row = session.scalars(
                select(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == patient_id,
                    AppointmentTable.status == "scheduled",
                    AppointmentTable.start_at >= self._now,
                )
                .order_by(AppointmentTable.start_at)
                .limit(1)
            ).first()
            if row is None:
                return None
            local = row.start_at
            return {
                "id": row.id,
                "start": local.isoformat(),
                "start_human": local.strftime("%d/%m/%Y %H:%M"),
                "service_code": row.service_code,
                "practitioner_id": row.practitioner_id,
                "branch_code": row.branch_code,
            }
