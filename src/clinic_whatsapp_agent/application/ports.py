"""Application ports (Protocols) implemented by adapters.

The application layer talks to persistence, secrets, audit and events only
through these protocols. Implementations live under ``adapters`` and are wired
by ``bootstrap``; repositories are asynchronous because their SQLite adapters
delegate blocking work to a worker thread.
"""

from __future__ import annotations

import builtins
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol, runtime_checkable

from langchain_core.language_models import BaseChatModel

from clinic_whatsapp_agent.application.dto import (
    Approval,
    AuditEntry,
    AuditEvent,
    AuditStatus,
    ChannelCapabilities,
    ChannelStatus,
    Conversation,
    EraseOutcome,
    EvalRun,
    IdentityAttemptRecord,
    Message,
    OutboundMessage,
    OutboxItem,
    Reminder,
    SendResult,
    Ticket,
    TraceRecord,
    User,
    UserSession,
)
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    Branch,
    Patient,
    Practitioner,
    Service,
)

__all__ = [
    "AppointmentRepository",
    "ApprovalRepository",
    "AuditLogPort",
    "CatalogRepository",
    "ChannelCapabilities",
    "ChannelPort",
    "ChannelRegistryPort",
    "ChannelStatus",
    "ChatModelPort",
    "Chunk",
    "Clock",
    "ConversationRepository",
    "EmbeddingError",
    "EmbeddingsPort",
    "EvalRunRepository",
    "EventBusPort",
    "IdentityAttemptRepository",
    "InboundEventRepository",
    "IndexReport",
    "KnowledgeRetrieverPort",
    "ModelHealth",
    "ModelInfo",
    "ModelUnavailable",
    "OutboxRepository",
    "PatientEraserPort",
    "PatientRepository",
    "ReminderRepository",
    "RetrievalResult",
    "SecretStorePort",
    "SendResult",
    "SessionRepository",
    "TicketRepository",
    "TraceStore",
    "TranscriberPort",
    "Transcript",
    "UserRepository",
]

ChatPurpose = Literal["agent", "summary"]


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """Identity of the configured chat or embedding model."""

    provider: str
    model: str
    purpose: ChatPurpose = "agent"
    base_url: str | None = None


@dataclass(frozen=True, slots=True)
class ModelHealth:
    """Result of a non-raising model reachability check."""

    ok: bool
    provider: str
    model: str
    reachable: bool
    model_present: bool
    detail: str | None = None
    latency_ms: float | None = None


class ModelUnavailable(RuntimeError):
    """Raised when a model cannot answer (timeout, offline or missing)."""

    def __init__(
        self,
        detail: str,
        *,
        provider: str | None = None,
        model: str | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.detail = detail
        super().__init__(f"{provider or 'model'} ({model or 'unknown'}): {detail}")


class EmbeddingError(RuntimeError):
    """Raised when an embeddings provider fails after its retry budget."""


@runtime_checkable
class ChatModelPort(Protocol):
    """Provider-independent factory of LangChain chat models (D5)."""

    def chat_model(self, purpose: ChatPurpose = "agent") -> BaseChatModel: ...

    def describe(self) -> ModelInfo: ...

    async def health(self) -> ModelHealth: ...


@runtime_checkable
class EmbeddingsPort(Protocol):
    """Provider-independent embeddings adapter (D6)."""

    @property
    def embedder_id(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True, slots=True)
class Chunk:
    """One indexed knowledge chunk returned by retrieval."""

    id: int
    doc_id: str
    title: str
    heading: str
    text: str
    classification: str
    score: float = 0.0


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    """Ranked chunks together with the confidence of the vector retriever."""

    chunks: tuple[Chunk, ...]
    confidence: float
    mode: Literal["hybrid", "fts", "vector-fallback"]


@dataclass(frozen=True, slots=True)
class IndexReport:
    """Outcome of one ingestion pass over a knowledge scope."""

    scope: str
    embedder_id: str
    dimension: int
    documents: int
    chunks: int
    skipped_documents: int
    embedded_documents: int
    embed_calls: int
    rebuilt: bool


@runtime_checkable
class KnowledgeRetrieverPort(Protocol):
    """Hybrid full-text/vector retrieval over one isolated knowledge index."""

    @property
    def scope(self) -> str: ...

    async def search(
        self, query: str, *, scope: str | None = None, k: int = 5
    ) -> RetrievalResult: ...

    async def reindex(self) -> IndexReport: ...

    async def stats(self) -> dict[str, object]: ...


@dataclass(frozen=True, slots=True)
class Transcript:
    """Result of transcribing one voice note (D27)."""

    text: str
    language: str = "es"
    duration_s: float = 0.0
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0


@runtime_checkable
class TranscriberPort(Protocol):
    """Speech-to-text adapter for patient voice notes (D27/S47)."""

    @property
    def available(self) -> bool: ...

    async def transcribe(
        self, audio: bytes, mimetype: str, *, language: str = "es"
    ) -> Transcript: ...


@runtime_checkable
class Clock(Protocol):
    """Time source; every value is timezone-aware."""

    @property
    def tz(self) -> object: ...

    def now(self) -> datetime: ...

    def local_now(self) -> datetime: ...


class ChannelPort(Protocol):
    """One messaging channel adapter (D22); inbound is push-based."""

    @property
    def name(self) -> str: ...

    @property
    def capabilities(self) -> ChannelCapabilities: ...

    async def send(self, msg: OutboundMessage) -> SendResult: ...

    async def status(self) -> ChannelStatus: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class ChannelRegistryPort(Protocol):
    """Lookup of the channel adapters wired into the process."""

    def get(self, name: str) -> ChannelPort | None: ...

    def names(self) -> builtins.list[str]: ...


class CatalogRepository(Protocol):
    """Read-only access to the clinic catalog."""

    async def branches(self) -> builtins.list[Branch]: ...

    async def practitioners(self) -> builtins.list[Practitioner]: ...

    async def services(self) -> builtins.list[Service]: ...


class PatientRepository(Protocol):
    """Patient persistence (P1/P2 fields only)."""

    async def get(self, patient_id: str) -> Patient | None: ...

    async def find_by_cedula(self, cedula: str) -> Patient | None: ...

    async def find_by_phone(self, phone: str) -> Patient | None: ...

    async def find_minor_by_guardian(
        self, guardian_cedula: str, birth_date: date
    ) -> builtins.list[Patient]: ...

    async def search(self, query: str, *, limit: int = 50) -> builtins.list[Patient]: ...

    async def add(self, patient: Patient, *, now: datetime | None = None) -> Patient: ...

    async def update(self, patient: Patient) -> Patient: ...

    async def anonymise(self, patient_id: str, *, now: datetime) -> bool: ...


class PatientEraserPort(Protocol):
    """Anonymise P1-P3 data and cancel future appointments in one transaction."""

    async def erase(self, patient_id: str, *, now: datetime) -> EraseOutcome: ...


class AppointmentRepository(Protocol):
    """Appointment persistence and scheduling queries."""

    async def get(self, appointment_id: str) -> Appointment | None: ...

    async def list_for_patient(
        self,
        patient_id: str,
        *,
        include_past: bool = False,
        now: datetime | None = None,
    ) -> builtins.list[Appointment]: ...

    async def list_week(self, start: date, end: date) -> builtins.list[Appointment]: ...

    async def overlapping(
        self,
        practitioner_id: str,
        start_at: datetime,
        end_at: datetime,
        *,
        exclude_id: str | None = None,
    ) -> builtins.list[Appointment]: ...

    async def add(
        self, appointment: Appointment, *, now: datetime | None = None
    ) -> Appointment: ...

    async def set_status(
        self, appointment_id: str, status: AppointmentStatus, *, now: datetime | None = None
    ) -> Appointment | None: ...

    async def confirm(self, appointment_id: str, *, at: datetime) -> Appointment | None: ...

    async def move(
        self,
        appointment_id: str,
        *,
        start_at: datetime,
        duration_min: int,
        now: datetime | None = None,
    ) -> Appointment | None: ...

    async def add_change(  # noqa: PLR0913 - explicit change record fields
        self,
        appointment_id: str,
        *,
        kind: str,
        at: datetime,
        by_conversation_id: str | None = None,
        from_start_at: datetime | None = None,
        to_start_at: datetime | None = None,
    ) -> None: ...

    async def count_changes_since(
        self, appointment_id: str, *, kind: str, since: datetime
    ) -> int: ...

    async def upcoming_count(self, patient_id: str, *, now: datetime) -> int: ...

    async def has_service_history(
        self, patient_id: str, service_codes: Sequence[str], *, before: datetime | None = None
    ) -> bool: ...


class ConversationRepository(Protocol):
    """Conversation and message persistence."""

    async def get(self, conversation_id: str) -> Conversation | None: ...

    async def get_by_chat(self, channel: str, external_chat_id: str) -> Conversation | None: ...

    async def create(
        self, conversation: Conversation, *, now: datetime | None = None
    ) -> Conversation: ...

    async def save(
        self, conversation: Conversation, *, now: datetime | None = None
    ) -> Conversation: ...

    async def list(
        self,
        *,
        status: str | None = None,
        query: str | None = None,
        limit: int = 50,
    ) -> builtins.list[Conversation]: ...

    async def add_message(self, message: Message) -> Message: ...

    async def list_messages(
        self, conversation_id: str, *, limit: int = 100, before: datetime | None = None
    ) -> builtins.list[Message]: ...

    async def mark_read(self, conversation_id: str) -> None: ...


class InboundEventRepository(Protocol):
    """Persistent inbound dedupe registry."""

    async def register(
        self, channel: str, external_id: str, *, conversation_id: str | None = None
    ) -> bool: ...


class OutboxRepository(Protocol):
    """Persistent outbound queue with retry bookkeeping."""

    async def enqueue(self, item: OutboxItem) -> OutboxItem: ...

    async def claim_due(self, now: datetime, *, limit: int = 50) -> builtins.list[OutboxItem]: ...

    async def mark_sent(self, item_id: str, *, now: datetime) -> None: ...

    async def mark_retry(self, item_id: str, *, next_attempt_at: datetime, error: str) -> None: ...

    async def mark_dead(self, item_id: str, *, error: str) -> None: ...


class ApprovalRepository(Protocol):
    """Approval rows created by the policy gate."""

    async def create_idempotent(self, approval: Approval) -> tuple[Approval, bool]: ...

    async def get(self, approval_id: str) -> Approval | None: ...

    async def list(
        self, *, status: str | None = None, limit: int = 100
    ) -> builtins.list[Approval]: ...

    async def decide(
        self,
        approval_id: str,
        *,
        status: str,
        reason: str | None,
        decided_by: str,
        at: datetime,
    ) -> Approval | None: ...

    async def expire_due(self, now: datetime) -> builtins.list[Approval]: ...


class TicketRepository(Protocol):
    """Handoff tickets."""

    async def create(self, ticket: Ticket) -> Ticket: ...

    async def get(self, ticket_id: str) -> Ticket | None: ...

    async def list(
        self, *, conversation_id: str | None = None, status: str | None = None, limit: int = 100
    ) -> builtins.list[Ticket]: ...

    async def take(self, ticket_id: str, *, user_id: str, at: datetime) -> Ticket | None: ...

    async def close(self, ticket_id: str, *, at: datetime) -> Ticket | None: ...


class ReminderRepository(Protocol):
    """Appointment reminders and their lifecycle."""

    async def create(self, reminder: Reminder) -> Reminder: ...

    async def get(self, reminder_id: str) -> Reminder | None: ...

    async def get_for_appointment(self, appointment_id: str, *, kind: str) -> Reminder | None: ...

    async def list(
        self, *, status: str | None = None, limit: int = 100
    ) -> builtins.list[Reminder]: ...

    async def due(self, now: datetime, *, limit: int = 100) -> builtins.list[Reminder]: ...

    async def mark_sent(
        self, reminder_id: str, *, at: datetime, conversation_id: str | None = None
    ) -> None: ...

    async def rearm_for_appointment(
        self,
        appointment_id: str,
        *,
        kind: str,
        due_at: datetime,
        conversation_id: str | None = None,
    ) -> Reminder | None: ...

    async def mark_replied(self, reminder_id: str, *, at: datetime, action: str) -> None: ...

    async def mark_skipped(self, reminder_id: str, *, reason: str) -> None: ...

    async def mark_failed(self, reminder_id: str, *, error: str) -> None: ...

    async def cancel_for_appointment(self, appointment_id: str, *, kind: str) -> None: ...


class IdentityAttemptRepository(Protocol):
    """Cross-conversation identity attempt history (hash only)."""

    async def add(self, attempt: IdentityAttemptRecord) -> None: ...

    async def count_failures(self, cedula_hash: str, *, since: datetime) -> int: ...

    async def list_for_conversation(
        self, conversation_id: str
    ) -> builtins.list[IdentityAttemptRecord]: ...


class UserRepository(Protocol):
    """Local operator accounts."""

    async def create(self, user: User) -> User: ...

    async def get(self, user_id: str) -> User | None: ...

    async def find_by_username(self, username: str) -> User | None: ...

    async def list(self) -> builtins.list[User]: ...

    async def update(self, user: User) -> User: ...


class SessionRepository(Protocol):
    """Server-side sessions (token hashes only)."""

    async def create(self, session: UserSession) -> UserSession: ...

    async def get(self, token_hash: str) -> UserSession | None: ...

    async def update(self, session: UserSession) -> None: ...

    async def delete(self, token_hash: str) -> None: ...

    async def delete_for_user(self, user_id: str) -> None: ...


class AuditLogPort(Protocol):
    """Append-only, hash-chained audit log."""

    async def append(self, event: AuditEvent) -> AuditEntry: ...

    async def verify(self) -> AuditStatus: ...

    async def list(
        self,
        *,
        event: str | None = None,
        conversation_id: str | None = None,
        actor: str | None = None,
        limit: int = 100,
        before_seq: int | None = None,
    ) -> builtins.list[AuditEntry]: ...


class TraceStore(Protocol):
    """Persisted graph traces."""

    async def save(self, trace: TraceRecord) -> None: ...

    async def get(self, run_id: str) -> TraceRecord | None: ...

    async def list(
        self, *, conversation_id: str | None = None, limit: int = 50
    ) -> builtins.list[TraceRecord]: ...


class EvalRunRepository(Protocol):
    """Evaluation run summaries."""

    async def save(self, run: EvalRun) -> EvalRun: ...

    async def get(self, run_id: str) -> EvalRun | None: ...

    async def list(self, *, limit: int = 50) -> builtins.list[EvalRun]: ...


class SecretStorePort(Protocol):
    """User-scoped secret storage (never logged, never echoed by the API)."""

    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...

    def delete(self, name: str) -> bool: ...

    def has(self, name: str) -> bool: ...


class EventBusPort(Protocol):
    """In-process pub/sub with replay support for the SSE endpoint."""

    async def publish(self, event_type: str, payload: dict[str, object]) -> int: ...

    def subscribe(
        self, last_event_id: int | None = None
    ) -> AsyncIterator[tuple[int, str, dict[str, object]]]: ...
