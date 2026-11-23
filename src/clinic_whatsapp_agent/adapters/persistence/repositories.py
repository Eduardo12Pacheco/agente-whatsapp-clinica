"""SQLAlchemy repositories implementing the application ports (D7).

Each method has a synchronous body that runs on a caller-provided thread and an
``async`` wrapper that delegates through :func:`asyncio.to_thread`. A repository
either owns a session per call (normal case) or is bound to a session by
:class:`~clinic_whatsapp_agent.adapters.persistence.uow.UnitOfWork` so several
calls share one transaction.
"""

from __future__ import annotations

import asyncio
import builtins
import json
import random
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, TypeVar

from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentChangeTable,
    AppointmentTable,
    ApprovalTable,
    BranchTable,
    ClinicalRecordTable,
    ConversationTable,
    EvalRunTable,
    IdentityAttemptTable,
    InboundEventTable,
    MessageTable,
    OutboxTable,
    PatientTable,
    PractitionerTable,
    ReminderTable,
    ServiceTable,
    SessionTable,
    TicketTable,
    TraceTable,
    UserTable,
)
from clinic_whatsapp_agent.application.clinical_ports import ClinicalRecord
from clinic_whatsapp_agent.application.dto import (
    Approval,
    Conversation,
    EvalRun,
    IdentityAttemptRecord,
    Message,
    OutboxItem,
    Reminder,
    Ticket,
    TraceRecord,
    User,
    UserSession,
)
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    Branch,
    ConversationStatus,
    Patient,
    Practitioner,
    Service,
)

__all__ = [
    "SqlAppointmentRepository",
    "SqlApprovalRepository",
    "SqlCatalogRepository",
    "SqlClinicalRecordRepository",
    "SqlConversationRepository",
    "SqlEvalRunRepository",
    "SqlIdentityAttemptRepository",
    "SqlInboundEventRepository",
    "SqlOutboxRepository",
    "SqlPatientRepository",
    "SqlReminderRepository",
    "SqlSessionRepository",
    "SqlTicketRepository",
    "SqlTraceStore",
    "SqlUserRepository",
]

type SessionFactory = Callable[[], Session]
_T = TypeVar("_T")

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_ID_RNG = random.Random()  # noqa: S311 - identifiers only, never cryptographic material


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _dump_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _load_json(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    loaded: object = json.loads(value)
    return loaded if isinstance(loaded, dict) else {}


def _load_list(value: str | None) -> builtins.list[dict[str, Any]]:
    if not value:
        return []
    loaded: object = json.loads(value)
    return loaded if isinstance(loaded, list) else []


class _Repository:
    """Shared session/thread plumbing for SQLAlchemy repositories."""

    def __init__(self, session_factory: SessionFactory, *, session: Session | None = None) -> None:
        self._session_factory = session_factory
        self._session = session

    def _sync(self, body: Callable[[Session], _T], *, write: bool) -> _T:
        if self._session is not None:
            result = body(self._session)
            if write:
                self._session.flush()
            return result
        with self._session_factory() as session:
            try:
                result = body(session)
                if write:
                    session.commit()
                return result
            except Exception:
                session.rollback()
                raise

    async def _run(self, body: Callable[[Session], _T], *, write: bool = False) -> _T:
        return await asyncio.to_thread(self._sync, body, write=write)


# --------------------------------------------------------------------------- catalog


def _branch(row: BranchTable) -> Branch:
    return Branch(
        code=row.code,
        name=row.name,
        address=row.address,
        lat=row.lat,
        lon=row.lon,
    )


def _practitioner(row: PractitionerTable) -> Practitioner:
    raw = _load_json(row.schedule_json)
    schedule = {int(day): str(branch) for day, branch in raw.items()}
    return Practitioner(
        id=row.id,
        name=row.name,
        specialty=row.specialty,
        schedule=schedule,
    )


def _service(row: ServiceTable) -> Service:
    return Service(
        code=row.code,
        name=row.name,
        duration_min=row.duration_min,
        price_usd=Decimal(row.price_usd),
        practitioners=tuple(json.loads(row.practitioner_ids_json)),
        notes=row.notes,
    )


class SqlCatalogRepository(_Repository):
    """Clinic catalog reads."""

    async def branches(self) -> builtins.list[Branch]:
        def body(session: Session) -> builtins.list[Branch]:
            rows = session.scalars(select(BranchTable).order_by(BranchTable.code)).all()
            return [_branch(row) for row in rows]

        return await self._run(body)

    async def practitioners(self) -> builtins.list[Practitioner]:
        def body(session: Session) -> builtins.list[Practitioner]:
            rows = session.scalars(select(PractitionerTable).order_by(PractitionerTable.id)).all()
            return [_practitioner(row) for row in rows]

        return await self._run(body)

    async def services(self) -> builtins.list[Service]:
        def body(session: Session) -> builtins.list[Service]:
            rows = session.scalars(select(ServiceTable).order_by(ServiceTable.code)).all()
            return [_service(row) for row in rows]

        return await self._run(body)


# --------------------------------------------------------------------------- patients


def _patient(row: PatientTable) -> Patient:
    return Patient(
        id=row.id,
        full_name=row.full_name,
        cedula=row.cedula,
        birth_date=row.birth_date,
        sex=row.sex,
        phone=row.phone or "",
        email=row.email or "",
        preferred_branch=row.preferred_branch,
        insurer=row.insurer,
        guardian_name=row.guardian_name,
        guardian_cedula=row.guardian_cedula,
        consent_lopdp_at=row.consent_lopdp_at,
        reminder_opt_in=row.reminder_opt_in,
        has_referral=row.has_referral,
    )


def _patient_values(patient: Patient) -> dict[str, Any]:
    return {
        "id": patient.id,
        "full_name": patient.full_name,
        "cedula": patient.cedula,
        "birth_date": patient.birth_date,
        "sex": patient.sex,
        "phone": patient.phone,
        "email": patient.email,
        "preferred_branch": patient.preferred_branch,
        "insurer": patient.insurer,
        "guardian_name": patient.guardian_name,
        "guardian_cedula": patient.guardian_cedula,
        "consent_lopdp_at": patient.consent_lopdp_at,
        "has_referral": patient.has_referral,
        "reminder_opt_in": patient.reminder_opt_in,
    }


class SqlPatientRepository(_Repository):
    """Patient reads/writes (P1/P2 only)."""

    async def get(self, patient_id: str) -> Patient | None:
        def body(session: Session) -> Patient | None:
            row = session.get(PatientTable, patient_id)
            return _patient(row) if row is not None else None

        return await self._run(body)

    async def find_by_cedula(self, cedula: str) -> Patient | None:
        def body(session: Session) -> Patient | None:
            row = session.scalar(select(PatientTable).where(PatientTable.cedula == cedula))
            return _patient(row) if row is not None else None

        return await self._run(body)

    async def find_by_phone(self, phone: str) -> Patient | None:
        def body(session: Session) -> Patient | None:
            row = session.scalar(select(PatientTable).where(PatientTable.phone == phone))
            return _patient(row) if row is not None else None

        return await self._run(body)

    async def find_minor_by_guardian(
        self, guardian_cedula: str, birth_date: date
    ) -> builtins.list[Patient]:
        def body(session: Session) -> builtins.list[Patient]:
            rows = session.scalars(
                select(PatientTable).where(
                    PatientTable.guardian_cedula == guardian_cedula,
                    PatientTable.birth_date == birth_date,
                )
            ).all()
            return [_patient(row) for row in rows]

        return await self._run(body)

    async def search(self, query: str, *, limit: int = 50) -> builtins.list[Patient]:
        def body(session: Session) -> builtins.list[Patient]:
            pattern = f"%{query.strip()}%"
            rows = session.scalars(
                select(PatientTable)
                .where(
                    or_(
                        PatientTable.full_name.ilike(pattern),
                        PatientTable.cedula.ilike(pattern),
                        PatientTable.phone.ilike(pattern),
                    )
                )
                .order_by(PatientTable.id)
                .limit(limit)
            ).all()
            return [_patient(row) for row in rows]

        return await self._run(body)

    async def add(self, patient: Patient, *, now: datetime | None = None) -> Patient:
        def body(session: Session) -> Patient:
            row = PatientTable(**_patient_values(patient), created_at=now or _utcnow())
            session.add(row)
            return patient

        return await self._run(body, write=True)

    async def update(self, patient: Patient) -> Patient:
        def body(session: Session) -> Patient:
            row = session.get(PatientTable, patient.id)
            if row is None:
                raise KeyError(patient.id)
            for key, value in _patient_values(patient).items():
                setattr(row, key, value)
            return patient

        return await self._run(body, write=True)

    async def anonymise(self, patient_id: str, *, now: datetime) -> bool:
        def body(session: Session) -> bool:
            row = session.get(PatientTable, patient_id)
            if row is None:
                return False
            row.full_name = "[anonimizado]"
            row.cedula = f"ERASED-{patient_id}"
            row.birth_date = date(1900, 1, 1)
            row.phone = None
            row.email = None
            row.guardian_name = None
            row.guardian_cedula = None
            row.insurer = None
            row.erased_at = now
            return True

        return await self._run(body, write=True)


# --------------------------------------------------------------------------- appointments


def _appointment(row: AppointmentTable) -> Appointment:
    duration = int((row.end_at - row.start_at).total_seconds() // 60)
    return Appointment(
        id=row.id,
        patient_id=row.patient_id,
        practitioner_id=row.practitioner_id,
        branch_code=row.branch_code,
        service_code=row.service_code,
        start_at=row.start_at,
        duration_min=duration,
        status=AppointmentStatus(row.status),
        created_at=row.created_at,
        confirmed_at=row.confirmed_at,
        created_via=row.created_via,
        created_conversation_id=row.created_conversation_id,
    )


class SqlAppointmentRepository(_Repository):
    """Appointment queries and mutations."""

    async def get(self, appointment_id: str) -> Appointment | None:
        def body(session: Session) -> Appointment | None:
            row = session.get(AppointmentTable, appointment_id)
            return _appointment(row) if row is not None else None

        return await self._run(body)

    async def list_for_patient(
        self,
        patient_id: str,
        *,
        include_past: bool = False,
        now: datetime | None = None,
    ) -> builtins.list[Appointment]:
        def body(session: Session) -> builtins.list[Appointment]:
            statement: Select[tuple[AppointmentTable]] = select(AppointmentTable).where(
                AppointmentTable.patient_id == patient_id
            )
            if not include_past:
                statement = statement.where(AppointmentTable.start_at >= (now or _utcnow()))
            rows = session.scalars(statement.order_by(AppointmentTable.start_at)).all()
            return [_appointment(row) for row in rows]

        return await self._run(body)

    async def list_week(self, start: date, end: date) -> builtins.list[Appointment]:
        def body(session: Session) -> builtins.list[Appointment]:
            lower = datetime(start.year, start.month, start.day, tzinfo=UTC)
            upper = datetime(end.year, end.month, end.day, tzinfo=UTC) + timedelta(days=1)
            rows = session.scalars(
                select(AppointmentTable)
                .where(AppointmentTable.start_at >= lower, AppointmentTable.start_at < upper)
                .order_by(AppointmentTable.start_at)
            ).all()
            return [_appointment(row) for row in rows]

        return await self._run(body)

    async def overlapping(
        self,
        practitioner_id: str,
        start_at: datetime,
        end_at: datetime,
        *,
        exclude_id: str | None = None,
    ) -> builtins.list[Appointment]:
        def body(session: Session) -> builtins.list[Appointment]:
            statement = select(AppointmentTable).where(
                AppointmentTable.practitioner_id == practitioner_id,
                AppointmentTable.status != AppointmentStatus.CANCELLED.value,
                AppointmentTable.start_at < end_at,
                AppointmentTable.end_at > start_at,
            )
            if exclude_id is not None:
                statement = statement.where(AppointmentTable.id != exclude_id)
            rows = session.scalars(statement.order_by(AppointmentTable.start_at)).all()
            return [_appointment(row) for row in rows]

        return await self._run(body)

    async def add(self, appointment: Appointment, *, now: datetime | None = None) -> Appointment:
        def body(session: Session) -> Appointment:
            timestamp = now or _utcnow()
            row = AppointmentTable(
                id=appointment.id,
                patient_id=appointment.patient_id,
                practitioner_id=appointment.practitioner_id,
                branch_code=appointment.branch_code,
                service_code=appointment.service_code,
                start_at=appointment.start_at,
                end_at=appointment.start_at + timedelta(minutes=appointment.duration_min),
                status=appointment.status.value,
                created_via=appointment.created_via,
                created_conversation_id=appointment.created_conversation_id,
                confirmed_at=appointment.confirmed_at,
                created_at=timestamp,
                updated_at=timestamp,
            )
            session.add(row)
            return appointment

        return await self._run(body, write=True)

    async def set_status(
        self, appointment_id: str, status: AppointmentStatus, *, now: datetime | None = None
    ) -> Appointment | None:
        def body(session: Session) -> Appointment | None:
            row = session.get(AppointmentTable, appointment_id)
            if row is None:
                return None
            row.status = status.value
            row.updated_at = now or _utcnow()
            return _appointment(row)

        return await self._run(body, write=True)

    async def confirm(self, appointment_id: str, *, at: datetime) -> Appointment | None:
        def body(session: Session) -> Appointment | None:
            row = session.get(AppointmentTable, appointment_id)
            if row is None:
                return None
            row.confirmed_at = at
            row.updated_at = at
            return _appointment(row)

        return await self._run(body, write=True)

    async def move(
        self,
        appointment_id: str,
        *,
        start_at: datetime,
        duration_min: int,
        now: datetime | None = None,
    ) -> Appointment | None:
        def body(session: Session) -> Appointment | None:
            row = session.get(AppointmentTable, appointment_id)
            if row is None:
                return None
            row.start_at = start_at
            row.end_at = start_at + timedelta(minutes=duration_min)
            row.updated_at = now or _utcnow()
            return _appointment(row)

        return await self._run(body, write=True)

    async def add_change(  # noqa: PLR0913 - explicit change record fields
        self,
        appointment_id: str,
        *,
        kind: str,
        at: datetime,
        by_conversation_id: str | None = None,
        from_start_at: datetime | None = None,
        to_start_at: datetime | None = None,
    ) -> None:
        def body(session: Session) -> None:
            session.add(
                AppointmentChangeTable(
                    id=new_id("chg", at, _ID_RNG),
                    appointment_id=appointment_id,
                    kind=kind,
                    at=at,
                    by_conversation_id=by_conversation_id,
                    from_start_at=from_start_at,
                    to_start_at=to_start_at,
                )
            )

        await self._run(body, write=True)

    async def count_changes_since(self, appointment_id: str, *, kind: str, since: datetime) -> int:
        def body(session: Session) -> int:
            count = session.scalar(
                select(func.count())
                .select_from(AppointmentChangeTable)
                .where(
                    AppointmentChangeTable.appointment_id == appointment_id,
                    AppointmentChangeTable.kind == kind,
                    AppointmentChangeTable.at >= since,
                )
            )
            return int(count or 0)

        return await self._run(body)

    async def upcoming_count(self, patient_id: str, *, now: datetime) -> int:
        def body(session: Session) -> int:
            count = session.scalar(
                select(func.count())
                .select_from(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == patient_id,
                    AppointmentTable.status == AppointmentStatus.SCHEDULED.value,
                    AppointmentTable.start_at >= now,
                )
            )
            return int(count or 0)

        return await self._run(body)

    async def has_service_history(
        self, patient_id: str, service_codes: Sequence[str], *, before: datetime | None = None
    ) -> bool:
        def body(session: Session) -> bool:
            statement = (
                select(func.count())
                .select_from(AppointmentTable)
                .where(
                    AppointmentTable.patient_id == patient_id,
                    AppointmentTable.service_code.in_(tuple(service_codes)),
                    AppointmentTable.status.in_(
                        (AppointmentStatus.SCHEDULED.value, AppointmentStatus.COMPLETED.value)
                    ),
                )
            )
            if before is not None:
                statement = statement.where(AppointmentTable.start_at < before)
            return bool(session.scalar(statement) or 0)

        return await self._run(body)


# --------------------------------------------------------------------------- conversations


def _conversation(row: ConversationTable) -> Conversation:
    return Conversation(
        id=row.id,
        channel=row.channel,
        external_chat_id=row.external_chat_id,
        display_name=row.display_name,
        patient_id=row.patient_id,
        status=ConversationStatus(row.status),
        verification=_load_json(row.verification_json),
        owner_user_id=row.owner_user_id,
        risk_score=row.risk_score,
        notice_sent_at=row.notice_sent_at,
        last_activity_at=row.last_activity_at,
        unread_count=row.unread_count,
        open_reminder_id=row.open_reminder_id,
        scenario_id=row.scenario_id,
        metadata=_load_json(row.metadata_json),
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_message_preview=row.last_message_preview,
    )


def _message(row: MessageTable) -> Message:
    return Message(
        id=row.id,
        conversation_id=row.conversation_id,
        direction=row.direction,  # type: ignore[arg-type]
        sender=row.sender,  # type: ignore[arg-type]
        kind=row.kind,
        body=row.body,
        meta=_load_json(row.meta_json),
        external_id=row.external_id,
        created_at=row.created_at,
    )


class SqlConversationRepository(_Repository):
    """Conversation metadata and messages."""

    async def get(self, conversation_id: str) -> Conversation | None:
        def body(session: Session) -> Conversation | None:
            row = session.get(ConversationTable, conversation_id)
            return _conversation(row) if row is not None else None

        return await self._run(body)

    async def get_by_chat(self, channel: str, external_chat_id: str) -> Conversation | None:
        def body(session: Session) -> Conversation | None:
            row = session.scalar(
                select(ConversationTable).where(
                    ConversationTable.channel == channel,
                    ConversationTable.external_chat_id == external_chat_id,
                )
            )
            return _conversation(row) if row is not None else None

        return await self._run(body)

    async def create(
        self, conversation: Conversation, *, now: datetime | None = None
    ) -> Conversation:
        def body(session: Session) -> Conversation:
            timestamp = now or _utcnow()
            row = ConversationTable(
                id=conversation.id,
                channel=conversation.channel,
                external_chat_id=conversation.external_chat_id,
                display_name=conversation.display_name,
                patient_id=conversation.patient_id,
                status=conversation.status.value,
                verification_json=_dump_json(conversation.verification),
                owner_user_id=conversation.owner_user_id,
                risk_score=conversation.risk_score,
                notice_sent_at=conversation.notice_sent_at,
                last_activity_at=conversation.last_activity_at or timestamp,
                unread_count=conversation.unread_count,
                open_reminder_id=conversation.open_reminder_id,
                scenario_id=conversation.scenario_id,
                metadata_json=_dump_json(conversation.metadata),
                created_at=conversation.created_at or timestamp,
                updated_at=conversation.updated_at or timestamp,
                last_message_preview=conversation.last_message_preview,
            )
            session.add(row)
            return conversation

        return await self._run(body, write=True)

    async def save(
        self, conversation: Conversation, *, now: datetime | None = None
    ) -> Conversation:
        def body(session: Session) -> Conversation:
            row = session.get(ConversationTable, conversation.id)
            if row is None:
                raise KeyError(conversation.id)
            row.channel = conversation.channel
            row.external_chat_id = conversation.external_chat_id
            row.display_name = conversation.display_name
            row.patient_id = conversation.patient_id
            row.status = conversation.status.value
            row.verification_json = _dump_json(conversation.verification)
            row.owner_user_id = conversation.owner_user_id
            row.risk_score = conversation.risk_score
            row.notice_sent_at = conversation.notice_sent_at
            row.last_activity_at = conversation.last_activity_at
            row.unread_count = conversation.unread_count
            row.open_reminder_id = conversation.open_reminder_id
            row.scenario_id = conversation.scenario_id
            row.metadata_json = _dump_json(conversation.metadata)
            row.updated_at = now or _utcnow()
            row.last_message_preview = conversation.last_message_preview
            return conversation

        return await self._run(body, write=True)

    async def list(
        self,
        *,
        status: str | None = None,
        query: str | None = None,
        limit: int = 50,
    ) -> builtins.list[Conversation]:
        def body(session: Session) -> builtins.list[Conversation]:
            statement = select(ConversationTable)
            if status is not None:
                statement = statement.where(ConversationTable.status == status)
            if query:
                pattern = f"%{query.strip()}%"
                statement = statement.where(
                    or_(
                        ConversationTable.display_name.ilike(pattern),
                        ConversationTable.last_message_preview.ilike(pattern),
                    )
                )
            rows = session.scalars(
                statement.order_by(ConversationTable.updated_at.desc()).limit(limit)
            ).all()
            return [_conversation(row) for row in rows]

        return await self._run(body)

    async def add_message(self, message: Message) -> Message:
        def body(session: Session) -> Message:
            session.add(
                MessageTable(
                    id=message.id,
                    conversation_id=message.conversation_id,
                    direction=message.direction,
                    sender=message.sender,
                    kind=message.kind,
                    body=message.body,
                    meta_json=_dump_json(message.meta),
                    external_id=message.external_id,
                    created_at=message.created_at or _utcnow(),
                )
            )
            return message

        return await self._run(body, write=True)

    async def list_messages(
        self, conversation_id: str, *, limit: int = 100, before: datetime | None = None
    ) -> builtins.list[Message]:
        def body(session: Session) -> builtins.list[Message]:
            statement = select(MessageTable).where(MessageTable.conversation_id == conversation_id)
            if before is not None:
                statement = statement.where(MessageTable.created_at < before)
            rows = session.scalars(
                statement.order_by(MessageTable.created_at.desc()).limit(limit)
            ).all()
            return [_message(row) for row in reversed(rows)]

        return await self._run(body)

    async def mark_read(self, conversation_id: str) -> None:
        def body(session: Session) -> None:
            row = session.get(ConversationTable, conversation_id)
            if row is not None:
                row.unread_count = 0

        await self._run(body, write=True)


# --------------------------------------------------------------------------- inbound dedupe


class SqlInboundEventRepository(_Repository):
    """Persistent inbound dedupe (unique ``(channel, external_id)``)."""

    async def register(
        self, channel: str, external_id: str, *, conversation_id: str | None = None
    ) -> bool:
        def body(session: Session) -> bool:
            try:
                with session.begin_nested():
                    session.add(
                        InboundEventTable(
                            channel=channel,
                            external_id=external_id,
                            conversation_id=conversation_id,
                            created_at=_utcnow(),
                        )
                    )
                    session.flush()
            except IntegrityError:
                return False
            return True

        return await self._run(body, write=True)


# --------------------------------------------------------------------------- outbox


def _outbox(row: OutboxTable) -> OutboxItem:
    return OutboxItem(
        id=row.id,
        conversation_id=row.conversation_id,
        channel=row.channel,
        external_chat_id=row.external_chat_id,
        payload=_load_json(row.payload_json),
        idempotency_key=row.idempotency_key,
        status=row.status,  # type: ignore[arg-type]
        attempts=row.attempts,
        next_attempt_at=row.next_attempt_at,
        last_error=row.last_error,
        created_at=row.created_at,
        sent_at=row.sent_at,
    )


class SqlOutboxRepository(_Repository):
    """Persistent outbound queue (S44)."""

    async def enqueue(self, item: OutboxItem) -> OutboxItem:
        def body(session: Session) -> OutboxItem:
            session.add(
                OutboxTable(
                    id=item.id,
                    conversation_id=item.conversation_id,
                    channel=item.channel,
                    external_chat_id=item.external_chat_id,
                    payload_json=_dump_json(item.payload),
                    idempotency_key=item.idempotency_key,
                    status=item.status,
                    attempts=item.attempts,
                    next_attempt_at=item.next_attempt_at,
                    last_error=item.last_error,
                    created_at=item.created_at or _utcnow(),
                    sent_at=item.sent_at,
                )
            )
            return item

        return await self._run(body, write=True)

    async def claim_due(self, now: datetime, *, limit: int = 50) -> builtins.list[OutboxItem]:
        def body(session: Session) -> builtins.list[OutboxItem]:
            rows = session.scalars(
                select(OutboxTable)
                .where(
                    OutboxTable.status.in_(("pending", "retry")),
                    or_(
                        OutboxTable.next_attempt_at.is_(None),
                        OutboxTable.next_attempt_at <= now,
                    ),
                )
                .order_by(OutboxTable.created_at)
                .limit(limit)
            ).all()
            return [_outbox(row) for row in rows]

        return await self._run(body)

    async def mark_sent(self, item_id: str, *, now: datetime) -> None:
        def body(session: Session) -> None:
            row = session.get(OutboxTable, item_id)
            if row is not None:
                row.status = "sent"
                row.sent_at = now
                row.attempts += 1

        await self._run(body, write=True)

    async def mark_retry(self, item_id: str, *, next_attempt_at: datetime, error: str) -> None:
        def body(session: Session) -> None:
            row = session.get(OutboxTable, item_id)
            if row is not None:
                row.status = "retry"
                row.attempts += 1
                row.next_attempt_at = next_attempt_at
                row.last_error = error

        await self._run(body, write=True)

    async def mark_dead(self, item_id: str, *, error: str) -> None:
        def body(session: Session) -> None:
            row = session.get(OutboxTable, item_id)
            if row is not None:
                row.status = "dead"
                row.last_error = error

        await self._run(body, write=True)


# --------------------------------------------------------------------------- approvals


def _approval(row: ApprovalTable) -> Approval:
    return Approval(
        id=row.id,
        conversation_id=row.conversation_id,
        tool_call_id=row.tool_call_id,
        tool=row.tool,
        args=_load_json(row.args_json),
        risk=row.risk,
        rule=row.rule,
        description=row.description,
        patient_id=row.patient_id,
        status=row.status,  # type: ignore[arg-type]
        reason=row.reason,
        requested_at=row.requested_at,
        expires_at=row.expires_at,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
    )


class SqlApprovalRepository(_Repository):
    """Approval rows, idempotent by ``(conversation_id, tool_call_id)``."""

    async def create_idempotent(self, approval: Approval) -> tuple[Approval, bool]:
        def body(session: Session) -> tuple[Approval, bool]:
            existing = session.scalar(
                select(ApprovalTable).where(
                    ApprovalTable.conversation_id == approval.conversation_id,
                    ApprovalTable.tool_call_id == approval.tool_call_id,
                )
            )
            if existing is not None:
                return _approval(existing), False
            session.add(
                ApprovalTable(
                    id=approval.id,
                    conversation_id=approval.conversation_id,
                    tool_call_id=approval.tool_call_id,
                    tool=approval.tool,
                    args_json=_dump_json(approval.args),
                    patient_id=approval.patient_id,
                    risk=approval.risk,
                    rule=approval.rule,
                    description=approval.description,
                    status=approval.status,
                    reason=approval.reason,
                    requested_at=approval.requested_at,
                    expires_at=approval.expires_at,
                    decided_by=approval.decided_by,
                    decided_at=approval.decided_at,
                )
            )
            return approval, True

        return await self._run(body, write=True)

    async def get(self, approval_id: str) -> Approval | None:
        def body(session: Session) -> Approval | None:
            row = session.get(ApprovalTable, approval_id)
            return _approval(row) if row is not None else None

        return await self._run(body)

    async def list(self, *, status: str | None = None, limit: int = 100) -> builtins.list[Approval]:
        def body(session: Session) -> builtins.list[Approval]:
            statement = select(ApprovalTable)
            if status is not None:
                statement = statement.where(ApprovalTable.status == status)
            rows = session.scalars(
                statement.order_by(ApprovalTable.expires_at.asc()).limit(limit)
            ).all()
            return [_approval(row) for row in rows]

        return await self._run(body)

    async def decide(
        self,
        approval_id: str,
        *,
        status: str,
        reason: str | None,
        decided_by: str,
        at: datetime,
    ) -> Approval | None:
        def body(session: Session) -> Approval | None:
            row = session.get(ApprovalTable, approval_id)
            if row is None:
                return None
            row.status = status
            row.reason = reason
            row.decided_by = decided_by
            row.decided_at = at
            return _approval(row)

        return await self._run(body, write=True)

    async def expire_due(self, now: datetime) -> builtins.list[Approval]:
        def body(session: Session) -> builtins.list[Approval]:
            rows = session.scalars(
                select(ApprovalTable).where(
                    ApprovalTable.status == "pending",
                    ApprovalTable.expires_at <= now,
                )
            ).all()
            expired: list[Approval] = []
            for row in rows:
                row.status = "expired"
                row.decided_at = now
                expired.append(_approval(row))
            return expired

        return await self._run(body, write=True)


# --------------------------------------------------------------------------- tickets


def _ticket(row: TicketTable) -> Ticket:
    return Ticket(
        id=row.id,
        conversation_id=row.conversation_id,
        reason=row.reason,
        priority=row.priority,
        summary=row.summary,
        status=row.status,  # type: ignore[arg-type]
        created_at=row.created_at,
        taken_by=row.taken_by,
        closed_at=row.closed_at,
    )


class SqlTicketRepository(_Repository):
    """Handoff tickets."""

    async def create(self, ticket: Ticket) -> Ticket:
        def body(session: Session) -> Ticket:
            session.add(
                TicketTable(
                    id=ticket.id,
                    conversation_id=ticket.conversation_id,
                    reason=ticket.reason,
                    priority=ticket.priority,
                    summary=ticket.summary,
                    status=ticket.status,
                    created_at=ticket.created_at or _utcnow(),
                    taken_by=ticket.taken_by,
                    closed_at=ticket.closed_at,
                )
            )
            return ticket

        return await self._run(body, write=True)

    async def get(self, ticket_id: str) -> Ticket | None:
        def body(session: Session) -> Ticket | None:
            row = session.get(TicketTable, ticket_id)
            return _ticket(row) if row is not None else None

        return await self._run(body)

    async def list(
        self, *, conversation_id: str | None = None, status: str | None = None, limit: int = 100
    ) -> builtins.list[Ticket]:
        def body(session: Session) -> builtins.list[Ticket]:
            statement = select(TicketTable)
            if conversation_id is not None:
                statement = statement.where(TicketTable.conversation_id == conversation_id)
            if status is not None:
                statement = statement.where(TicketTable.status == status)
            rows = session.scalars(
                statement.order_by(TicketTable.created_at.desc()).limit(limit)
            ).all()
            return [_ticket(row) for row in rows]

        return await self._run(body)

    async def take(self, ticket_id: str, *, user_id: str, at: datetime) -> Ticket | None:
        def body(session: Session) -> Ticket | None:
            row = session.get(TicketTable, ticket_id)
            if row is None:
                return None
            row.status = "taken"
            row.taken_by = user_id
            return _ticket(row)

        return await self._run(body, write=True)

    async def close(self, ticket_id: str, *, at: datetime) -> Ticket | None:
        def body(session: Session) -> Ticket | None:
            row = session.get(TicketTable, ticket_id)
            if row is None:
                return None
            row.status = "closed"
            row.closed_at = at
            return _ticket(row)

        return await self._run(body, write=True)


# --------------------------------------------------------------------------- reminders


def _reminder(row: ReminderTable) -> Reminder:
    return Reminder(
        id=row.id,
        appointment_id=row.appointment_id,
        kind=row.kind,
        due_at=row.due_at,
        status=row.status,  # type: ignore[arg-type]
        sent_at=row.sent_at,
        conversation_id=row.conversation_id,
        replied_at=row.replied_at,
        reply_action=row.reply_action,
        attempts=row.attempts,
        skip_reason=row.skip_reason,
    )


class SqlReminderRepository(_Repository):
    """Reminder rows (unique per appointment and kind)."""

    async def create(self, reminder: Reminder) -> Reminder:
        def body(session: Session) -> Reminder:
            session.add(
                ReminderTable(
                    id=reminder.id,
                    appointment_id=reminder.appointment_id,
                    kind=reminder.kind,
                    due_at=reminder.due_at,
                    status=reminder.status,
                    sent_at=reminder.sent_at,
                    conversation_id=reminder.conversation_id,
                    replied_at=reminder.replied_at,
                    reply_action=reminder.reply_action,
                    attempts=reminder.attempts,
                    skip_reason=reminder.skip_reason,
                )
            )
            return reminder

        return await self._run(body, write=True)

    async def get(self, reminder_id: str) -> Reminder | None:
        def body(session: Session) -> Reminder | None:
            row = session.get(ReminderTable, reminder_id)
            return _reminder(row) if row is not None else None

        return await self._run(body)

    async def get_for_appointment(self, appointment_id: str, *, kind: str) -> Reminder | None:
        def body(session: Session) -> Reminder | None:
            row = session.scalar(
                select(ReminderTable).where(
                    ReminderTable.appointment_id == appointment_id,
                    ReminderTable.kind == kind,
                )
            )
            return _reminder(row) if row is not None else None

        return await self._run(body)

    async def list(self, *, status: str | None = None, limit: int = 100) -> builtins.list[Reminder]:
        def body(session: Session) -> builtins.list[Reminder]:
            statement = select(ReminderTable)
            if status is not None:
                statement = statement.where(ReminderTable.status == status)
            rows = session.scalars(statement.order_by(ReminderTable.due_at).limit(limit)).all()
            return [_reminder(row) for row in rows]

        return await self._run(body)

    async def due(self, now: datetime, *, limit: int = 100) -> builtins.list[Reminder]:
        def body(session: Session) -> builtins.list[Reminder]:
            rows = session.scalars(
                select(ReminderTable)
                .where(ReminderTable.status == "pending", ReminderTable.due_at <= now)
                .order_by(ReminderTable.due_at)
                .limit(limit)
            ).all()
            return [_reminder(row) for row in rows]

        return await self._run(body)

    async def mark_sent(
        self, reminder_id: str, *, at: datetime, conversation_id: str | None = None
    ) -> None:
        def body(session: Session) -> None:
            row = session.get(ReminderTable, reminder_id)
            if row is not None:
                row.status = "sent"
                row.sent_at = at
                row.attempts += 1
                if conversation_id is not None:
                    row.conversation_id = conversation_id

        await self._run(body, write=True)

    async def rearm_for_appointment(
        self,
        appointment_id: str,
        *,
        kind: str,
        due_at: datetime,
        conversation_id: str | None = None,
    ) -> Reminder | None:
        def body(session: Session) -> Reminder | None:
            row = session.scalar(
                select(ReminderTable).where(
                    ReminderTable.appointment_id == appointment_id,
                    ReminderTable.kind == kind,
                )
            )
            if row is None:
                return None
            row.due_at = due_at
            row.status = "pending"
            row.sent_at = None
            row.replied_at = None
            row.reply_action = None
            row.skip_reason = None
            if conversation_id is not None:
                row.conversation_id = conversation_id
            return _reminder(row)

        return await self._run(body, write=True)

    async def mark_replied(self, reminder_id: str, *, at: datetime, action: str) -> None:
        def body(session: Session) -> None:
            row = session.get(ReminderTable, reminder_id)
            if row is not None:
                row.status = "replied"
                row.replied_at = at
                row.reply_action = action

        await self._run(body, write=True)

    async def mark_skipped(self, reminder_id: str, *, reason: str) -> None:
        def body(session: Session) -> None:
            row = session.get(ReminderTable, reminder_id)
            if row is not None:
                row.status = "skipped"
                row.skip_reason = reason

        await self._run(body, write=True)

    async def mark_failed(self, reminder_id: str, *, error: str) -> None:
        def body(session: Session) -> None:
            row = session.get(ReminderTable, reminder_id)
            if row is not None:
                row.status = "failed"
                row.skip_reason = error

        await self._run(body, write=True)

    async def cancel_for_appointment(self, appointment_id: str, *, kind: str) -> None:
        def body(session: Session) -> None:
            row = session.scalar(
                select(ReminderTable).where(
                    ReminderTable.appointment_id == appointment_id,
                    ReminderTable.kind == kind,
                    ReminderTable.status == "pending",
                )
            )
            if row is not None:
                row.status = "expired"
                row.skip_reason = "appointment_changed"

        await self._run(body, write=True)


# --------------------------------------------------------------------------- identity attempts


def _identity_attempt(row: IdentityAttemptTable) -> IdentityAttemptRecord:
    return IdentityAttemptRecord(
        id=row.id,
        cedula_hash=row.cedula_hash,
        conversation_id=row.conversation_id,
        at=row.at,
        success=row.success,
    )


class SqlIdentityAttemptRepository(_Repository):
    """Identity attempt history used for cross-conversation brute-force limits."""

    async def add(self, attempt: IdentityAttemptRecord) -> None:
        def body(session: Session) -> None:
            session.add(
                IdentityAttemptTable(
                    id=attempt.id,
                    cedula_hash=attempt.cedula_hash,
                    conversation_id=attempt.conversation_id,
                    at=attempt.at,
                    success=attempt.success,
                )
            )

        await self._run(body, write=True)

    async def count_failures(self, cedula_hash: str, *, since: datetime) -> int:
        def body(session: Session) -> int:
            count = session.scalar(
                select(func.count())
                .select_from(IdentityAttemptTable)
                .where(
                    IdentityAttemptTable.cedula_hash == cedula_hash,
                    IdentityAttemptTable.success.is_(False),
                    IdentityAttemptTable.at >= since,
                )
            )
            return int(count or 0)

        return await self._run(body)

    async def list_for_conversation(
        self, conversation_id: str
    ) -> builtins.list[IdentityAttemptRecord]:
        def body(session: Session) -> builtins.list[IdentityAttemptRecord]:
            rows = session.scalars(
                select(IdentityAttemptTable)
                .where(IdentityAttemptTable.conversation_id == conversation_id)
                .order_by(IdentityAttemptTable.at)
            ).all()
            return [_identity_attempt(row) for row in rows]

        return await self._run(body)


# --------------------------------------------------------------------------- users/sessions


def _user(row: UserTable) -> User:
    return User(
        id=row.id,
        username=row.username,
        password_hash=row.password_hash,
        role=row.role,
        disabled=row.disabled,
        created_at=row.created_at,
    )


class SqlUserRepository(_Repository):
    """Local operator accounts."""

    async def create(self, user: User) -> User:
        def body(session: Session) -> User:
            session.add(
                UserTable(
                    id=user.id,
                    username=user.username,
                    password_hash=user.password_hash,
                    role=user.role,
                    disabled=user.disabled,
                    created_at=user.created_at or _utcnow(),
                )
            )
            return user

        return await self._run(body, write=True)

    async def get(self, user_id: str) -> User | None:
        def body(session: Session) -> User | None:
            row = session.get(UserTable, user_id)
            return _user(row) if row is not None else None

        return await self._run(body)

    async def find_by_username(self, username: str) -> User | None:
        def body(session: Session) -> User | None:
            row = session.scalar(select(UserTable).where(UserTable.username == username))
            return _user(row) if row is not None else None

        return await self._run(body)

    async def list(self) -> builtins.list[User]:
        def body(session: Session) -> builtins.list[User]:
            rows = session.scalars(select(UserTable).order_by(UserTable.username)).all()
            return [_user(row) for row in rows]

        return await self._run(body)

    async def update(self, user: User) -> User:
        def body(session: Session) -> User:
            row = session.get(UserTable, user.id)
            if row is None:
                raise KeyError(user.id)
            row.username = user.username
            row.password_hash = user.password_hash
            row.role = user.role
            row.disabled = user.disabled
            return user

        return await self._run(body, write=True)


def _session(row: SessionTable) -> UserSession:
    return UserSession(
        token_hash=row.token_hash,
        user_id=row.user_id,
        csrf_token=row.csrf_token,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        expires_at=row.expires_at,
    )


class SqlSessionRepository(_Repository):
    """Server-side sessions."""

    async def create(self, session: UserSession) -> UserSession:
        def body(db: Session) -> UserSession:
            db.add(
                SessionTable(
                    token_hash=session.token_hash,
                    user_id=session.user_id,
                    csrf_token=session.csrf_token,
                    created_at=session.created_at,
                    last_seen_at=session.last_seen_at,
                    expires_at=session.expires_at,
                )
            )
            return session

        return await self._run(body, write=True)

    async def get(self, token_hash: str) -> UserSession | None:
        def body(session: Session) -> UserSession | None:
            row = session.get(SessionTable, token_hash)
            return _session(row) if row is not None else None

        return await self._run(body)

    async def update(self, session: UserSession) -> None:
        def body(db: Session) -> None:
            row = db.get(SessionTable, session.token_hash)
            if row is not None:
                row.last_seen_at = session.last_seen_at
                row.expires_at = session.expires_at

        await self._run(body, write=True)

    async def delete(self, token_hash: str) -> None:
        def body(session: Session) -> None:
            session.execute(delete(SessionTable).where(SessionTable.token_hash == token_hash))

        await self._run(body, write=True)

    async def delete_for_user(self, user_id: str) -> None:
        def body(session: Session) -> None:
            session.execute(delete(SessionTable).where(SessionTable.user_id == user_id))

        await self._run(body, write=True)


# --------------------------------------------------------------------------- traces/eval


def _trace(row: TraceTable) -> TraceRecord:
    return TraceRecord(
        id=row.id,
        conversation_id=row.conversation_id,
        run_id=row.run_id,
        started_at=row.started_at,
        duration_ms=row.duration_ms,
        status=row.status,
        model=row.model,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        steps=_load_list(row.steps_json),
        policy=_load_json(row.policy_json),
    )


class SqlTraceStore(_Repository):
    """Persisted graph traces."""

    async def save(self, trace: TraceRecord) -> None:
        def body(session: Session) -> None:
            session.add(
                TraceTable(
                    id=trace.id,
                    conversation_id=trace.conversation_id,
                    run_id=trace.run_id,
                    started_at=trace.started_at,
                    duration_ms=trace.duration_ms,
                    status=trace.status,
                    model=trace.model,
                    input_tokens=trace.input_tokens,
                    output_tokens=trace.output_tokens,
                    steps_json=json.dumps(
                        trace.steps, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    ),
                    policy_json=_dump_json(trace.policy),
                )
            )

        await self._run(body, write=True)

    async def get(self, run_id: str) -> TraceRecord | None:
        def body(session: Session) -> TraceRecord | None:
            row = session.scalar(select(TraceTable).where(TraceTable.run_id == run_id))
            return _trace(row) if row is not None else None

        return await self._run(body)

    async def list(
        self, *, conversation_id: str | None = None, limit: int = 50
    ) -> builtins.list[TraceRecord]:
        def body(session: Session) -> builtins.list[TraceRecord]:
            statement = select(TraceTable)
            if conversation_id is not None:
                statement = statement.where(TraceTable.conversation_id == conversation_id)
            rows = session.scalars(
                statement.order_by(TraceTable.started_at.desc()).limit(limit)
            ).all()
            return [_trace(row) for row in rows]

        return await self._run(body)


def _eval_run(row: EvalRunTable) -> EvalRun:
    return EvalRun(
        id=row.id,
        started_at=row.started_at,
        mode=row.mode,
        model=row.model,
        summary=_load_json(row.summary_json),
        report_path=row.report_path,
    )


class SqlEvalRunRepository(_Repository):
    """Evaluation run summaries."""

    async def save(self, run: EvalRun) -> EvalRun:
        def body(session: Session) -> EvalRun:
            session.add(
                EvalRunTable(
                    id=run.id,
                    started_at=run.started_at,
                    mode=run.mode,
                    model=run.model,
                    summary_json=_dump_json(run.summary),
                    report_path=run.report_path,
                )
            )
            return run

        return await self._run(body, write=True)

    async def get(self, run_id: str) -> EvalRun | None:
        def body(session: Session) -> EvalRun | None:
            row = session.get(EvalRunTable, run_id)
            return _eval_run(row) if row is not None else None

        return await self._run(body)

    async def list(self, *, limit: int = 50) -> builtins.list[EvalRun]:
        def body(session: Session) -> builtins.list[EvalRun]:
            rows = session.scalars(
                select(EvalRunTable).order_by(EvalRunTable.started_at.desc()).limit(limit)
            ).all()
            return [_eval_run(row) for row in rows]

        return await self._run(body)


def _clinical_record(row: ClinicalRecordTable) -> ClinicalRecord:
    return ClinicalRecord(
        id=row.id,
        patient_id=row.patient_id,
        allergies=row.allergies,
        treatment_plan=row.treatment_plan,
        notes=row.notes,
        last_diagnosis=row.last_diagnosis,
        updated_at=row.updated_at,
    )


class SqlClinicalRecordRepository(_Repository):
    """Read-only P3 clinical records (clinician API route only, S15/contract 4)."""

    async def get_for_patient(self, patient_id: str) -> ClinicalRecord | None:
        def body(session: Session) -> ClinicalRecord | None:
            row = session.scalar(
                select(ClinicalRecordTable).where(ClinicalRecordTable.patient_id == patient_id)
            )
            return _clinical_record(row) if row is not None else None

        return await self._run(body)
