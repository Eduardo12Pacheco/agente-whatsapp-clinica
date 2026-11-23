"""Typed data-transfer objects shared by repositories, services and the API.

The objects in this module are plain dataclasses: they carry values between the
application layer and its adapters without leaking SQLAlchemy rows or framework
types. Timestamps are timezone-aware UTC values; business dates are ``date``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from clinic_whatsapp_agent.application.events import AgentEvent
from clinic_whatsapp_agent.domain.models import (
    ConversationStatus,
)

__all__ = [
    "Approval",
    "AuditEntry",
    "AuditEvent",
    "AuditStatus",
    "ChannelCapabilities",
    "ChannelStatus",
    "Conversation",
    "EraseOutcome",
    "EvalRun",
    "HandleResult",
    "IdentityAttemptRecord",
    "InboundMessage",
    "Message",
    "OutboundMessage",
    "OutboxItem",
    "Reminder",
    "SendResult",
    "ServiceRecord",
    "Ticket",
    "TraceRecord",
    "User",
    "UserSession",
]

type Direction = Literal["in", "out"]
type Sender = Literal["patient", "agent", "operator", "system"]
type JsonObject = dict[str, Any]
type MessageKind = Literal["text", "voice", "image", "sticker", "document", "location", "other"]


@dataclass(frozen=True, slots=True)
class ChannelCapabilities:
    """What a channel adapter can deliver (D22)."""

    quick_reply_buttons: bool = False
    typing_indicator: bool = False
    max_text: int = 4096
    template_messages: bool = False


@dataclass(frozen=True, slots=True)
class ChannelStatus:
    """Health/connection state reported by a channel adapter."""

    name: str
    state: str
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class SendResult:
    """Outcome of one outbound send attempt."""

    ok: bool
    external_id: str | None = None
    detail: str | None = None
    retryable: bool = True


@dataclass(frozen=True, slots=True)
class InboundMessage:
    """A normalised inbound message arriving from any channel (D22)."""

    channel: str
    external_chat_id: str
    external_message_id: str
    sender_id: str
    text: str | None
    kind: MessageKind = "text"
    sender_phone: str | None = None
    display_name: str | None = None
    media: JsonObject | None = None
    location: JsonObject | None = None
    received_at: datetime | None = None
    raw_ref: str | None = None
    scenario_id: str | None = None


@dataclass(frozen=True, slots=True)
class OutboundMessage:
    """A normalised outbound message handed to a channel adapter (D22)."""

    conversation_id: str
    channel: str
    external_chat_id: str
    text: str
    quick_replies: tuple[str, ...] = ()
    kind: Literal["session", "template"] = "session"
    template_name: str | None = None
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class HandleResult:
    """Result of one conversation-service turn (SDK/API/CLI contract)."""

    conversation_id: str
    status: str
    replies: tuple[OutboundMessage, ...] = ()
    events: tuple[AgentEvent, ...] = ()
    approval: Approval | None = None
    duplicate: bool = False
    trace_id: str | None = None


# Free-text status values that are part of the public contract but do not (yet)
# warrant a domain enum.
OutboxStatus = Literal["pending", "sent", "retry", "dead"]
ApprovalStatus = Literal["pending", "approved", "rejected", "expired"]
TicketStatus = Literal["open", "taken", "closed"]
ReminderStatus = Literal["pending", "sent", "replied", "expired", "skipped", "failed"]


@dataclass(frozen=True, slots=True)
class EraseOutcome:
    """Result of anonymising one patient (S36/LOPDP right to erasure)."""

    patient_id: str
    existed: bool
    cancelled_appointments: int = 0
    anonymised_conversations: int = 0
    anonymised_messages: int = 0


@dataclass(frozen=True, slots=True)
class Conversation:
    """A patient conversation in one channel."""

    id: str
    channel: str
    external_chat_id: str
    display_name: str | None = None
    patient_id: str | None = None
    status: ConversationStatus = ConversationStatus.BOT
    verification: JsonObject = field(default_factory=dict)
    owner_user_id: str | None = None
    risk_score: int = 0
    notice_sent_at: datetime | None = None
    last_activity_at: datetime | None = None
    unread_count: int = 0
    open_reminder_id: str | None = None
    scenario_id: str | None = None
    metadata: JsonObject = field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    last_message_preview: str | None = None


@dataclass(frozen=True, slots=True)
class Message:
    """A stored conversation message (inbound or outbound)."""

    id: str
    conversation_id: str
    direction: Direction
    sender: Sender
    kind: str
    body: str
    meta: JsonObject = field(default_factory=dict)
    external_id: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class OutboxItem:
    """An outbound message waiting for delivery."""

    id: str
    conversation_id: str
    channel: str
    external_chat_id: str
    payload: JsonObject
    idempotency_key: str
    status: OutboxStatus = "pending"
    attempts: int = 0
    next_attempt_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime | None = None
    sent_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Approval:
    """A pending or resolved human approval for a high-risk tool call."""

    id: str
    conversation_id: str
    tool_call_id: str
    tool: str
    args: JsonObject
    risk: str
    rule: str | None
    description: str
    patient_id: str | None = None
    status: ApprovalStatus = "pending"
    reason: str | None = None
    requested_at: datetime | None = None
    expires_at: datetime | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Ticket:
    """A human-handoff ticket owned by the operator console."""

    id: str
    conversation_id: str
    reason: str
    priority: str
    summary: str
    status: TicketStatus = "open"
    created_at: datetime | None = None
    taken_by: str | None = None
    closed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Reminder:
    """A scheduled appointment reminder."""

    id: str
    appointment_id: str
    kind: str
    due_at: datetime
    status: ReminderStatus = "pending"
    sent_at: datetime | None = None
    conversation_id: str | None = None
    replied_at: datetime | None = None
    reply_action: str | None = None
    attempts: int = 0
    skip_reason: str | None = None


@dataclass(frozen=True, slots=True)
class IdentityAttemptRecord:
    """One persisted identity-verification attempt (cédula hash only)."""

    id: str
    cedula_hash: str
    conversation_id: str
    at: datetime
    success: bool


@dataclass(frozen=True, slots=True)
class User:
    """A local operator account (password hash only, never the password)."""

    id: str
    username: str
    password_hash: str
    role: str
    disabled: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class UserSession:
    """A server-side operator session (only the token hash is stored)."""

    token_hash: str
    user_id: str
    csrf_token: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class TraceRecord:
    """A persisted graph run trace (payloads redacted before storage)."""

    id: str
    conversation_id: str
    run_id: str
    started_at: datetime
    duration_ms: int
    status: str
    model: str
    input_tokens: int
    output_tokens: int
    steps: list[JsonObject] = field(default_factory=list)
    policy: JsonObject = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class EvalRun:
    """One evaluation run summary."""

    id: str
    started_at: datetime
    mode: str
    model: str
    summary: JsonObject
    report_path: str | None = None


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """An event submitted to the append-only audit log."""

    ts: datetime
    actor_type: Literal["patient", "agent", "operator", "system"]
    actor_id: str
    event: str
    conversation_id: str | None = None
    target: str | None = None
    details: JsonObject = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """A persisted audit row, including its chain links."""

    seq: int
    ts: datetime
    actor_type: str
    actor_id: str
    event: str
    conversation_id: str | None
    target: str | None
    details: JsonObject
    prev_hash: str
    hash: str


@dataclass(frozen=True, slots=True)
class AuditStatus:
    """Result of verifying the audit hash chain."""

    ok: bool
    count: int
    first_broken_seq: int | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ServiceRecord:
    """A service row with its price as a decimal."""

    code: str
    name: str
    duration_min: int
    price_usd: Decimal
    practitioners: tuple[str, ...]
    notes: str = ""


@dataclass(frozen=True, slots=True)
class PatientSearchResult:
    """A compact patient row used by search/list endpoints."""

    id: str
    full_name: str
    cedula: str
    phone: str
    birth_date: date
    preferred_branch: str
    insurer: str | None
