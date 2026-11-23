"""Patient erasure use case (LOPDP right to suppression, S36)."""

from __future__ import annotations

from datetime import UTC, datetime

from clinic_whatsapp_agent.application.dto import AuditEvent, EraseOutcome
from clinic_whatsapp_agent.application.ports import AuditLogPort, PatientEraserPort

__all__ = ["PrivacyService"]


class PrivacyService:
    """Anonymise a patient and append the ``privacy.erased`` tombstone."""

    def __init__(self, eraser: PatientEraserPort, audit: AuditLogPort) -> None:
        self._eraser = eraser
        self._audit = audit

    async def erase(
        self,
        patient_id: str,
        *,
        now: datetime | None = None,
        actor_id: str = "admin",
    ) -> EraseOutcome:
        """Erase ``patient_id`` and audit the event when the patient existed."""
        timestamp = now or datetime.now(UTC)
        outcome = await self._eraser.erase(patient_id, now=timestamp)
        if outcome.existed:
            await self._audit.append(
                AuditEvent(
                    ts=timestamp,
                    actor_type="system",
                    actor_id=actor_id,
                    event="privacy.erased",
                    target=patient_id,
                    details={"patient_id": patient_id},
                )
            )
        return outcome
