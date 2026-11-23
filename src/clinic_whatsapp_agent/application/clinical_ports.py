"""Clinical-record port (P3).

This module is deliberately separate from ``application.ports``: the graph, the
conversation service and channel adapters must never import it (import-linter
contract 4). Only the clinician API route reads P3 data, through this port.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

__all__ = ["ClinicalRecord", "ClinicalRecordPort"]


@dataclass(frozen=True, slots=True)
class ClinicalRecord:
    """The P3 clinical record of one patient."""

    id: str
    patient_id: str
    allergies: str
    treatment_plan: str
    notes: str
    last_diagnosis: str
    updated_at: datetime | None = None


class ClinicalRecordPort(Protocol):
    """Read-only access to P3 data for the clinician route."""

    async def get_for_patient(self, patient_id: str) -> ClinicalRecord | None: ...
