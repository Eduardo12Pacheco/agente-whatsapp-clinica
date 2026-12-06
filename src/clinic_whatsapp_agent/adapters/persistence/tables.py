"""SQLAlchemy table definitions with field-level P0-P4 classification tags (S15).

Every column carries ``info={"classification": "P0".."P4"}``; ``tests/unit/
persistence/test_tables.py`` fails when a column is untagged, when a P3 column
appears outside ``clinical_records``, or when the P4 set changes unexpectedly.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Protocol, cast

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from clinic_whatsapp_agent.adapters.persistence.db import Base, UtcDate, UtcDateTime

__all__ = [
    "AppStateTable",
    "AppointmentChangeTable",
    "AppointmentTable",
    "ApprovalTable",
    "AuditLogTable",
    "Base",
    "BranchTable",
    "ClinicalRecordTable",
    "ConversationTable",
    "EvalRunTable",
    "IdentityAttemptTable",
    "InboundEventTable",
    "MessageTable",
    "OutboxTable",
    "PatientTable",
    "PractitionerTable",
    "ReminderTable",
    "ServiceTable",
    "SessionTable",
    "SettingsOverrideTable",
    "TicketTable",
    "TraceTable",
    "UserTable",
]


def _info(level: str) -> dict[str, str]:
    return {"classification": level}


class BranchTable(Base):
    """Clinic branches (public catalog)."""

    __tablename__ = "branches"

    code: Mapped[str] = mapped_column(String(8), primary_key=True, info=_info("P0"))
    name: Mapped[str] = mapped_column(String(120), info=_info("P0"))
    address: Mapped[str] = mapped_column(String(240), info=_info("P0"))
    phone: Mapped[str] = mapped_column(String(40), info=_info("P0"))
    lat: Mapped[float] = mapped_column(Float, info=_info("P0"))
    lon: Mapped[float] = mapped_column(Float, info=_info("P0"))
    hours_json: Mapped[str] = mapped_column(Text, info=_info("P0"))


class PractitionerTable(Base):
    """Practitioners and their weekly branch assignment (public catalog)."""

    __tablename__ = "practitioners"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_info("P0"))
    name: Mapped[str] = mapped_column(String(120), info=_info("P0"))
    specialty: Mapped[str] = mapped_column(String(120), info=_info("P0"))
    schedule_json: Mapped[str] = mapped_column(Text, info=_info("P0"))


class ServiceTable(Base):
    """Services, durations and prices (public catalog)."""

    __tablename__ = "services"

    code: Mapped[str] = mapped_column(String(8), primary_key=True, info=_info("P0"))
    name: Mapped[str] = mapped_column(String(160), info=_info("P0"))
    duration_min: Mapped[int] = mapped_column(Integer, info=_info("P0"))
    price_usd: Mapped[Decimal] = mapped_column(Numeric(8, 2), info=_info("P0"))
    practitioner_ids_json: Mapped[str] = mapped_column(Text, info=_info("P0"))
    notes: Mapped[str] = mapped_column(Text, default="", info=_info("P0"))


class PatientTable(Base):
    """Synthetic patient identity and contact data (P1) plus preferences (P2)."""

    __tablename__ = "patients"

    id: Mapped[str] = mapped_column(String(16), primary_key=True, info=_info("P1"))
    full_name: Mapped[str] = mapped_column(String(160), info=_info("P1"))
    cedula: Mapped[str] = mapped_column(String(16), info=_info("P1"))
    birth_date: Mapped[date] = mapped_column(UtcDate, info=_info("P1"))
    sex: Mapped[str] = mapped_column(String(16), info=_info("P1"))
    phone: Mapped[str | None] = mapped_column(String(40), info=_info("P1"))
    email: Mapped[str | None] = mapped_column(String(160), info=_info("P1"))
    guardian_name: Mapped[str | None] = mapped_column(String(160), info=_info("P1"))
    guardian_cedula: Mapped[str | None] = mapped_column(String(16), info=_info("P1"))
    consent_lopdp_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P1"))
    consent_text_version: Mapped[str | None] = mapped_column(String(40), info=_info("P1"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P1"))
    erased_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P1"))
    preferred_branch: Mapped[str] = mapped_column(String(8), info=_info("P2"))
    insurer: Mapped[str | None] = mapped_column(String(120), info=_info("P2"))
    has_referral: Mapped[bool] = mapped_column(Boolean, default=False, info=_info("P2"))
    reminder_opt_in: Mapped[bool] = mapped_column(Boolean, default=True, info=_info("P2"))


class ClinicalRecordTable(Base):
    """P3 clinical data: only readable through the clinician API route."""

    __tablename__ = "clinical_records"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P1"))
    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patients.id"), unique=True, info=_info("P1")
    )
    allergies: Mapped[str] = mapped_column(Text, info=_info("P3"))
    treatment_plan: Mapped[str] = mapped_column(Text, info=_info("P3"))
    notes: Mapped[str] = mapped_column(Text, info=_info("P3"))
    last_diagnosis: Mapped[str] = mapped_column(Text, info=_info("P3"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P1"))


class AppointmentTable(Base):
    """Booked appointments (P2)."""

    __tablename__ = "appointments"
    __table_args__ = (
        Index("ix_appointments_patient_start", "patient_id", "start_at"),
        Index("ix_appointments_practitioner_start", "practitioner_id", "start_at"),
    )

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P2"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), info=_info("P2"))
    practitioner_id: Mapped[str] = mapped_column(String(8), info=_info("P2"))
    branch_code: Mapped[str] = mapped_column(String(8), info=_info("P2"))
    service_code: Mapped[str] = mapped_column(String(8), info=_info("P2"))
    start_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P2"))
    end_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P2"))
    status: Mapped[str] = mapped_column(String(16), info=_info("P2"))
    created_via: Mapped[str | None] = mapped_column(String(24), info=_info("P2"))
    created_conversation_id: Mapped[str | None] = mapped_column(String(24), info=_info("P2"))
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))


class AppointmentChangeTable(Base):
    """Audit trail of appointment changes (P2)."""

    __tablename__ = "appointment_changes"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P2"))
    appointment_id: Mapped[str] = mapped_column(ForeignKey("appointments.id"), info=_info("P2"))
    kind: Mapped[str] = mapped_column(String(16), info=_info("P2"))
    at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P2"))
    by_conversation_id: Mapped[str | None] = mapped_column(String(24), info=_info("P2"))
    from_start_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))
    to_start_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))


class ConversationTable(Base):
    """Conversation metadata and ownership (P4, with P1/P2 projections)."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("channel", "external_chat_id", name="uq_conversations_chat"),
        Index("ix_conversations_status_updated", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    channel: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    external_chat_id: Mapped[str] = mapped_column(String(120), info=_info("P1"))
    display_name: Mapped[str | None] = mapped_column(String(160), info=_info("P1"))
    patient_id: Mapped[str | None] = mapped_column(String(16), info=_info("P1"))
    status: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    verification_json: Mapped[str] = mapped_column(Text, default="{}", info=_info("P4"))
    owner_user_id: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))
    risk_score: Mapped[int] = mapped_column(Integer, default=0, info=_info("P4"))
    notice_sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    last_activity_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    unread_count: Mapped[int] = mapped_column(Integer, default=0, info=_info("P4"))
    open_reminder_id: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))
    scenario_id: Mapped[str | None] = mapped_column(String(64), info=_info("P4"))
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    last_message_preview: Mapped[str | None] = mapped_column(String(240), info=_info("P2"))


class MessageTable(Base):
    """Stored conversation messages (body P2; envelope P4)."""

    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_created", "conversation_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), info=_info("P4"))
    direction: Mapped[str] = mapped_column(String(8), info=_info("P4"))
    sender: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    kind: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    body: Mapped[str] = mapped_column(Text, info=_info("P2"))
    meta_json: Mapped[str] = mapped_column(Text, default="{}", info=_info("P4"))
    external_id: Mapped[str | None] = mapped_column(String(160), info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class InboundEventTable(Base):
    """Persistent inbound dedupe registry."""

    __tablename__ = "inbound_events"
    __table_args__ = (PrimaryKeyConstraint("channel", "external_id", name="pk_inbound_events"),)

    channel: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    external_id: Mapped[str] = mapped_column(String(160), info=_info("P4"))
    conversation_id: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class OutboxTable(Base):
    """Persistent outbound queue (S44)."""

    __tablename__ = "outbox"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_outbox_idempotency"),
        Index("ix_outbox_status_next", "status", "next_attempt_at"),
    )

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    channel: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    external_chat_id: Mapped[str] = mapped_column(String(120), info=_info("P1"))
    payload_json: Mapped[str] = mapped_column(Text, info=_info("P2"))
    idempotency_key: Mapped[str] = mapped_column(String(120), info=_info("P4"))
    status: Mapped[str] = mapped_column(String(16), default="pending", info=_info("P4"))
    attempts: Mapped[int] = mapped_column(Integer, default=0, info=_info("P4"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    last_error: Mapped[str | None] = mapped_column(Text, info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class ApprovalTable(Base):
    """Human approvals for high-risk tool calls (S20)."""

    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint("conversation_id", "tool_call_id", name="uq_approvals_call"),
        Index("ix_approvals_status_expires", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    tool_call_id: Mapped[str] = mapped_column(String(120), info=_info("P4"))
    tool: Mapped[str] = mapped_column(String(64), info=_info("P4"))
    args_json: Mapped[str] = mapped_column(Text, info=_info("P4"))
    patient_id: Mapped[str | None] = mapped_column(String(16), info=_info("P4"))
    risk: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    rule: Mapped[str | None] = mapped_column(String(64), info=_info("P4"))
    description: Mapped[str] = mapped_column(Text, info=_info("P2"))
    status: Mapped[str] = mapped_column(String(16), default="pending", info=_info("P4"))
    reason: Mapped[str | None] = mapped_column(Text, info=_info("P4"))
    requested_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    decided_by: Mapped[str | None] = mapped_column(String(64), info=_info("P4"))
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class TicketTable(Base):
    """Human-handoff tickets."""

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    reason: Mapped[str] = mapped_column(String(64), info=_info("P4"))
    priority: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    summary: Mapped[str] = mapped_column(Text, info=_info("P2"))
    status: Mapped[str] = mapped_column(String(16), default="open", info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    taken_by: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class ReminderTable(Base):
    """Appointment reminders (P2)."""

    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("appointment_id", "kind", name="uq_reminders_appointment"),)

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P2"))
    appointment_id: Mapped[str] = mapped_column(ForeignKey("appointments.id"), info=_info("P2"))
    kind: Mapped[str] = mapped_column(String(32), info=_info("P2"))
    due_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P2"))
    status: Mapped[str] = mapped_column(String(16), default="pending", info=_info("P2"))
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))
    conversation_id: Mapped[str | None] = mapped_column(String(24), info=_info("P2"))
    replied_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P2"))
    reply_action: Mapped[str | None] = mapped_column(String(16), info=_info("P2"))
    attempts: Mapped[int] = mapped_column(Integer, default=0, info=_info("P2"))
    skip_reason: Mapped[str | None] = mapped_column(String(64), info=_info("P2"))


class IdentityAttemptTable(Base):
    """Cross-conversation identity attempts (cédula hash only)."""

    __tablename__ = "identity_attempts"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    cedula_hash: Mapped[str] = mapped_column(String(64), info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))
    success: Mapped[bool] = mapped_column(Boolean, info=_info("P4"))


class AuditLogTable(Base):
    """Append-only hash-chained audit log (S56)."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_event", "event"),
        {"sqlite_autoincrement": True},
    )

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, info=_info("P4"))
    ts: Mapped[str] = mapped_column(String(32), info=_info("P4"))
    actor_type: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    actor_id: Mapped[str] = mapped_column(String(80), info=_info("P4"))
    event: Mapped[str] = mapped_column(String(80), info=_info("P4"))
    conversation_id: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))
    target: Mapped[str | None] = mapped_column(String(160), info=_info("P4"))
    details: Mapped[str] = mapped_column(Text, info=_info("P4"))
    prev_hash: Mapped[str] = mapped_column(String(64), info=_info("P4"))
    hash: Mapped[str] = mapped_column(String(64), info=_info("P4"))


class TraceTable(Base):
    """Graph run traces (redacted)."""

    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    conversation_id: Mapped[str] = mapped_column(String(24), info=_info("P4"))
    run_id: Mapped[str] = mapped_column(String(64), unique=True, info=_info("P4"))
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))
    duration_ms: Mapped[int] = mapped_column(Integer, info=_info("P4"))
    status: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    model: Mapped[str] = mapped_column(String(120), info=_info("P4"))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, info=_info("P4"))
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, info=_info("P4"))
    steps_json: Mapped[str] = mapped_column(Text, default="[]", info=_info("P4"))
    policy_json: Mapped[str] = mapped_column(Text, default="{}", info=_info("P4"))


class UserTable(Base):
    """Local operator accounts (argon2id hashes only)."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    username: Mapped[str] = mapped_column(String(80), unique=True, info=_info("P4"))
    password_hash: Mapped[str] = mapped_column(String(255), info=_info("P4"))
    role: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, info=_info("P4"))
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))


class SessionTable(Base):
    """Server-side sessions (token and CSRF values stored as hashes/tokens)."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True, info=_info("P4"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), info=_info("P4"))
    csrf_token: Mapped[str] = mapped_column(String(80), info=_info("P4"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))


class EvalRunTable(Base):
    """Evaluation run summaries."""

    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, info=_info("P4"))
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, info=_info("P4"))
    mode: Mapped[str] = mapped_column(String(16), info=_info("P4"))
    model: Mapped[str] = mapped_column(String(120), info=_info("P4"))
    summary_json: Mapped[str] = mapped_column(Text, default="{}", info=_info("P4"))
    report_path: Mapped[str | None] = mapped_column(String(320), info=_info("P4"))


class SettingsOverrideTable(Base):
    """Runtime setting overrides written from the Settings screen."""

    __tablename__ = "settings_overrides"

    key: Mapped[str] = mapped_column(String(80), primary_key=True, info=_info("P4"))
    value: Mapped[str] = mapped_column(Text, info=_info("P4"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, info=_info("P4"))
    updated_by: Mapped[str | None] = mapped_column(String(24), info=_info("P4"))


class AppStateTable(Base):
    """Small key/value application state (schema version markers, flags)."""

    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(String(80), primary_key=True, info=_info("P4"))
    value: Mapped[str] = mapped_column(Text, info=_info("P4"))


_AUDIT_TRIGGERS = (
    (
        "audit_log_no_update",
        "CREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log "
        "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END",
    ),
    (
        "audit_log_no_delete",
        "CREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log "
        "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END",
    ),
)


class _Executable(Protocol):
    def exec_driver_sql(self, statement: str) -> object: ...


def create_audit_triggers(connection: object) -> None:
    """Install the ``BEFORE UPDATE/DELETE`` abort triggers (defence in depth)."""
    executable = cast("_Executable", connection)
    for _name, statement in _AUDIT_TRIGGERS:
        executable.exec_driver_sql(statement)


@event.listens_for(AuditLogTable.__table__, "after_create")
def _audit_table_after_create(_target: object, connection: object, **_kwargs: object) -> None:
    create_audit_triggers(connection)
