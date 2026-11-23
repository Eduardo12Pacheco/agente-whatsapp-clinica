"""SQLite implementation of the LOPDP patient erasure (S36/T5).

One transaction anonymises P1-P3 data, cancels future scheduled appointments,
scrubs conversation/message text, skips pending reminders and returns counts for
the audit tombstone appended by :class:`PrivacyService`.
"""

from __future__ import annotations

import asyncio
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentChangeTable,
    AppointmentTable,
    ClinicalRecordTable,
    ConversationTable,
    MessageTable,
    OutboxTable,
    PatientTable,
    ReminderTable,
    TicketTable,
)
from clinic_whatsapp_agent.application.dto import EraseOutcome
from clinic_whatsapp_agent.domain.models import AppointmentStatus

__all__ = ["SqlPatientEraser"]

_ERASED_TEXT = "[eliminado]"
_ERASED_NAME = "[anonimizado]"


class SqlPatientEraser:
    """Anonymise one patient and everything that could identify them."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def erase_sync(self, patient_id: str, *, now: datetime) -> EraseOutcome:
        """Synchronous erase body (runs on a worker thread)."""
        with self._session_factory() as session:
            patient = session.get(PatientTable, patient_id)
            if patient is None:
                return EraseOutcome(patient_id=patient_id, existed=False)

            clinical = session.scalar(
                select(ClinicalRecordTable).where(ClinicalRecordTable.patient_id == patient_id)
            )
            if clinical is not None:
                clinical.allergies = _ERASED_TEXT
                clinical.treatment_plan = _ERASED_TEXT
                clinical.notes = _ERASED_TEXT
                clinical.last_diagnosis = _ERASED_TEXT
                clinical.updated_at = now

            future = session.scalars(
                select(AppointmentTable).where(
                    AppointmentTable.patient_id == patient_id,
                    AppointmentTable.status == AppointmentStatus.SCHEDULED.value,
                    AppointmentTable.start_at >= now,
                )
            ).all()
            for appointment in future:
                appointment.status = AppointmentStatus.CANCELLED.value
                appointment.updated_at = now
                session.add(
                    AppointmentChangeTable(
                        id=f"chg_erase_{appointment.id}",
                        appointment_id=appointment.id,
                        kind="cancel",
                        at=now,
                        by_conversation_id=None,
                        from_start_at=appointment.start_at,
                        to_start_at=None,
                    )
                )
            if future:
                session.execute(
                    update(ReminderTable)
                    .where(ReminderTable.appointment_id.in_([row.id for row in future]))
                    .where(ReminderTable.status == "pending")
                    .values(status="skipped", skip_reason="patient_erased")
                )

            conversations = session.scalars(
                select(ConversationTable).where(ConversationTable.patient_id == patient_id)
            ).all()
            conversation_ids = [row.id for row in conversations]
            messages = 0
            for conversation in conversations:
                conversation.display_name = _ERASED_NAME
                conversation.external_chat_id = f"erased-{conversation.id}"
                conversation.metadata_json = "{}"
                conversation.verification_json = "{}"
                conversation.open_reminder_id = None
                conversation.last_message_preview = None
                conversation.updated_at = now
            if conversation_ids:
                messages = int(
                    session.scalar(
                        select(func.count())
                        .select_from(MessageTable)
                        .where(MessageTable.conversation_id.in_(conversation_ids))
                    )
                    or 0
                )
                session.execute(
                    update(MessageTable)
                    .where(MessageTable.conversation_id.in_(conversation_ids))
                    .values(body=_ERASED_TEXT, meta_json="{}", external_id=None)
                )
                session.execute(
                    update(TicketTable)
                    .where(TicketTable.conversation_id.in_(conversation_ids))
                    .values(summary=_ERASED_TEXT)
                )
                for conversation_id in conversation_ids:
                    session.execute(
                        update(OutboxTable)
                        .where(OutboxTable.conversation_id == conversation_id)
                        .values(
                            payload_json='{"text":"[eliminado]"}',
                            external_chat_id=f"erased-{conversation_id}",
                        )
                    )

            patient.full_name = _ERASED_NAME
            patient.cedula = f"ERASED-{patient_id}"
            patient.birth_date = datetime(1900, 1, 1).date()
            patient.phone = None
            patient.email = None
            patient.guardian_name = None
            patient.guardian_cedula = None
            patient.insurer = None
            patient.erased_at = now
            session.commit()
            return EraseOutcome(
                patient_id=patient_id,
                existed=True,
                cancelled_appointments=len(future),
                anonymised_conversations=len(conversations),
                anonymised_messages=int(messages),
            )

    async def erase(self, patient_id: str, *, now: datetime) -> EraseOutcome:
        """Erase ``patient_id`` off the event loop."""
        return await asyncio.to_thread(self.erase_sync, patient_id, now=now)

    def __repr__(self) -> str:
        return f"SqlPatientEraser(session_factory={self._session_factory!r})"
