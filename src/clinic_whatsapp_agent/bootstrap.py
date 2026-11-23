"""Composition root: build the configured ports, services and compiled graph.

The container wires every adapter exactly once so the CLI, the SDK, the API and
the tests exercise the same production path. Application code never imports this
module; only interfaces (CLI/SDK/API) call :func:`build_container`.
"""

from __future__ import annotations

import importlib.util
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

import aiosqlite
import httpx
import yaml
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.channels.outbox_worker import OutboxWorker
from clinic_whatsapp_agent.adapters.channels.registry import ChannelRegistry
from clinic_whatsapp_agent.adapters.channels.simulator import SimulatorChannel
from clinic_whatsapp_agent.adapters.channels.webjs import WebjsChannel
from clinic_whatsapp_agent.adapters.clock import DemoClock, FrozenClock, SystemClock
from clinic_whatsapp_agent.adapters.embeddings.factory import (
    build_embedder as _build_embedder,
)
from clinic_whatsapp_agent.adapters.events import InMemoryEventBus
from clinic_whatsapp_agent.adapters.knowledge.retriever import SqliteHybridRetriever
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.adapters.llm.factory import build_chat_model as _build_chat_model
from clinic_whatsapp_agent.adapters.llm.fake import ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.scripts import (
    Script,
    ScriptContext,
    load_script_text,
)
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.adapters.media.faster_whisper_transcriber import (
    FasterWhisperTranscriber,
)
from clinic_whatsapp_agent.adapters.media.transcriber import UnavailableTranscriber
from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.protected_index import ProtectedIndexBuilder
from clinic_whatsapp_agent.adapters.persistence.repositories import (
    SqlAppointmentRepository,
    SqlApprovalRepository,
    SqlCatalogRepository,
    SqlClinicalRecordRepository,
    SqlConversationRepository,
    SqlEvalRunRepository,
    SqlIdentityAttemptRepository,
    SqlInboundEventRepository,
    SqlOutboxRepository,
    SqlPatientRepository,
    SqlReminderRepository,
    SqlSessionRepository,
    SqlTicketRepository,
    SqlTraceStore,
    SqlUserRepository,
)
from clinic_whatsapp_agent.adapters.persistence.seed import seed as load_seed
from clinic_whatsapp_agent.adapters.persistence.settings_store import SqlSettingsStore
from clinic_whatsapp_agent.adapters.persistence.tables import AppointmentTable, PatientTable
from clinic_whatsapp_agent.adapters.scheduler.approval_expiry import ApprovalExpiryWorker
from clinic_whatsapp_agent.adapters.scheduler.reminder_loop import ReminderScheduler
from clinic_whatsapp_agent.adapters.secrets import FileSecretStore
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.application.graph.builder import (
    build_graph,
    internal_document_shingles,
    invoke_graph,
)
from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.graph.gate import ToolExecutor
from clinic_whatsapp_agent.application.graph.prompts import render_filter_prompt
from clinic_whatsapp_agent.application.ports import (
    ChannelPort,
    ChatModelPort,
    Clock,
    EmbeddingsPort,
    SecretStorePort,
    TranscriberPort,
)
from clinic_whatsapp_agent.application.services.appointments_service import AppointmentsService
from clinic_whatsapp_agent.application.services.approvals_service import ApprovalsService
from clinic_whatsapp_agent.application.services.conversation_service import ConversationService
from clinic_whatsapp_agent.application.services.handoff_service import HandoffService
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.application.services.media_service import MediaService
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService
from clinic_whatsapp_agent.application.services.patients_service import PatientsService
from clinic_whatsapp_agent.application.services.reminders_service import RemindersService
from clinic_whatsapp_agent.config import ClockMode, ModelProvider, Settings
from clinic_whatsapp_agent.domain.policy.output_filter import OutputFilter

__all__ = [
    "Container",
    "build_chat_model",
    "build_clock",
    "build_container",
    "build_embedder",
    "build_graph",
    "build_knowledge_service",
    "build_secret_store",
    "build_transcriber",
    "internal_document_shingles",
    "invoke_graph",
    "open_checkpointer",
]

_FROZEN_DEMO = datetime.fromisoformat("2026-12-01T12:00:00").replace(tzinfo=None)


def build_secret_store(settings: Settings) -> FileSecretStore:
    """Open (and create on first write) the 0600 JSON secret store."""
    return FileSecretStore(settings.secrets_path)


def build_clock(
    settings: Settings,
    *,
    mode: ClockMode | None = None,
    frozen_at: datetime | None = None,
) -> Clock:
    """Build the clock selected by ``mode`` (or ``settings.clock``)."""
    selected = mode or settings.clock
    if selected == "demo":
        return DemoClock()
    if selected == "frozen":
        return FrozenClock(frozen_at or _guiayaquil_frozen())
    return SystemClock()


def _guiayaquil_frozen() -> datetime:
    from zoneinfo import ZoneInfo  # noqa: PLC0415 - only for the frozen demo clock

    return _FROZEN_DEMO.replace(tzinfo=ZoneInfo("America/Guayaquil"))


def build_chat_model(  # noqa: PLR0913 - mirrors the factory options
    settings: Settings,
    *,
    secret_store: SecretStorePort | None = None,
    fake_runtime: ScriptRuntime | None = None,
    fake_scripts: Mapping[str, Script] | None = None,
    fake_script_paths: Sequence[str | Path] | None = None,
    fake_default_script: str | None = None,
    fake_strict: bool = True,
    script_context: ScriptContext | None = None,
) -> ChatModelPort:
    """Build the configured chat-model adapter, creating the secret store if needed."""
    store = secret_store
    if store is None and settings.model_provider == "openai":
        store = build_secret_store(settings)
    return _build_chat_model(
        settings,
        secret_store=store,
        fake_runtime=fake_runtime,
        fake_scripts=fake_scripts,
        fake_script_paths=fake_script_paths,
        fake_default_script=fake_default_script,
        fake_strict=fake_strict,
        script_context=script_context,
    )


def build_embedder(
    settings: Settings,
    *,
    secret_store: SecretStorePort | None = None,
    api_key: str | None = None,
) -> EmbeddingsPort:
    """Build the configured embeddings adapter, creating the secret store if needed."""
    store = secret_store
    if store is None and settings.embed_provider == "openai":
        store = build_secret_store(settings)
    return _build_embedder(settings, secret_store=store, api_key=api_key)


def build_transcriber(settings: Settings) -> TranscriberPort:
    """Build the voice adapter: fake in demo mode, faster-whisper when installed.

    A missing optional dependency or model is not an error: the adapter reports
    ``available=False`` and the media service asks the patient to write instead
    (D27/S47).
    """
    if settings.model_provider == "fake":
        return FakeTranscriber()
    adapter = FasterWhisperTranscriber(settings.voice_model_dir, model_size=settings.voice_model)
    if adapter.available:
        return adapter
    if importlib.util.find_spec("faster_whisper") is None:
        return UnavailableTranscriber("faster-whisper not installed")
    return UnavailableTranscriber("whisper model not downloaded")


def build_knowledge_service(
    settings: Settings,
    *,
    embedder: EmbeddingsPort | None = None,
    embed_provider: ModelProvider | None = None,
) -> KnowledgeService:
    """Wire both isolated hybrid retrievers around the configured embedder."""
    adapter = embedder
    if adapter is None:
        effective = settings
        if embed_provider is not None:
            effective = settings.model_copy(update={"embed_provider": embed_provider})
        adapter = build_embedder(effective)
    public = SqliteHybridRetriever(
        SqliteKnowledgeIndex(settings.knowledge_public_path),
        adapter,
        scope="public",
        k_final=settings.rag_top_k,
    )
    operator = SqliteHybridRetriever(
        SqliteKnowledgeIndex(settings.knowledge_operator_path),
        adapter,
        scope="operator",
        k_final=settings.rag_top_k,
    )
    return KnowledgeService(
        public,
        operator,
        min_confidence=settings.rag_min_confidence,
    )


@asynccontextmanager
async def open_checkpointer(path: str | Path) -> AsyncIterator[AsyncSqliteSaver]:
    """Open the async SQLite checkpointer on a WAL connection (D4)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = await aiosqlite.connect(target)
    try:
        await connection.execute("PRAGMA journal_mode=WAL")
        await connection.execute("PRAGMA busy_timeout=5000")
        saver = AsyncSqliteSaver(connection)
        await saver.setup()
        yield saver
    finally:
        await connection.close()


class SqlPersonaResolver:
    """Resolve fake-script ``persona`` placeholders from the business database."""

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


class SqlAppointmentResolver:
    """Resolve ``appt.<patient>.next`` placeholders from the seeded appointments."""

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
            return {
                "id": row.id,
                "start": row.start_at.isoformat(),
                "start_human": row.start_at.strftime("%d/%m/%Y %H:%M"),
                "service_code": row.service_code,
                "practitioner_id": row.practitioner_id,
                "branch_code": row.branch_code,
            }


def _bundled_scripts(context: ScriptContext) -> dict[str, Script]:
    root = files("clinic_whatsapp_agent.sample_data").joinpath("fake_scripts")
    scripts: dict[str, Script] = {}
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if not entry.name.endswith(".yaml"):
            continue
        script = load_script_text(
            entry.read_text(encoding="utf-8"), context=context, source=entry.name
        )
        scripts[script.script_id] = script
    return scripts


def _scenario_scripts() -> dict[str, str]:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath("demo_scenarios.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
    scenarios = data.get("scenarios") or []
    mapping: dict[str, str] = {}
    for scenario in scenarios:
        if isinstance(scenario, Mapping) and scenario.get("id") and scenario.get("fake_script"):
            mapping[str(scenario["id"])] = str(scenario["fake_script"])
    return mapping


def _needs_seed(session_factory: sessionmaker[Session]) -> bool:
    with session_factory() as session:
        count = session.scalar(select(func.count()).select_from(PatientTable))
        return not count


@dataclass
class Container:
    """Fully wired application instance (one per process)."""

    settings: Settings
    clock: Clock
    engine: Any
    session_factory: sessionmaker[Session]
    deps: GraphDeps
    graph: Any
    knowledge: KnowledgeService
    events: InMemoryEventBus
    channels: ChannelRegistry
    conversation_service: ConversationService
    approvals_service: ApprovalsService
    reminders_service: RemindersService
    reminder_scheduler: ReminderScheduler
    approval_expiry_worker: ApprovalExpiryWorker
    outbox_worker: OutboxWorker
    webjs_channel: WebjsChannel | None
    traces: SqlTraceStore
    catalog: SqlCatalogRepository
    users: SqlUserRepository
    sessions: SqlSessionRepository
    eval_runs: SqlEvalRunRepository
    clinical: SqlClinicalRecordRepository
    settings_store: SqlSettingsStore
    checkpointer_cm: Any = field(repr=False)
    checkpointer: Any = field(default=None, repr=False)

    async def aclose(self) -> None:
        """Release the checkpointer connection, SQLAlchemy engine and indexes."""
        await self.outbox_worker.stop()
        await self.channels.stop_all()
        await self.checkpointer_cm.__aexit__(None, None, None)
        self.knowledge.close()
        self.engine.dispose()

    def has_pending_workers(self) -> bool:
        """Return whether the schedulers were started for this container."""
        return self.reminder_scheduler.running or self.approval_expiry_worker.running

    async def swap_model(
        self,
        *,
        chat_model: ChatModelPort | None = None,
        embedder: EmbeddingsPort | None = None,
    ) -> None:
        """Rebuild the chat model (and optionally embeddings) at runtime.

        ``PUT /settings/model`` calls this after persisting the override. The
        compiled graph is rebuilt around the same SQLite checkpointer so pending
        conversations and approvals survive the swap.
        """
        context = ScriptContext(
            personas=SqlPersonaResolver(self.session_factory),
            appointments=SqlAppointmentResolver(self.session_factory, now=self.clock.now()),
        )
        if chat_model is None:
            scripts = _bundled_scripts(context) if self.settings.model_provider == "fake" else None
            chat_model = build_chat_model(
                self.settings,
                fake_scripts=scripts,
                fake_default_script="free" if self.settings.model_provider == "fake" else None,
                fake_strict=False,
                script_context=context,
            )
        knowledge = self.knowledge
        if embedder is not None:
            knowledge = build_knowledge_service(self.settings, embedder=embedder)
            await knowledge.ensure_indexes()
            if knowledge is not self.knowledge:
                self.knowledge.close()
        deps = replace(self.deps, chat_model=chat_model, knowledge=knowledge)
        graph = build_graph(deps, checkpointer=self.checkpointer)
        self.deps = deps
        self.graph = graph
        self.knowledge = knowledge
        self.conversation_service.reconfigure(deps=deps, graph=graph)
        deps.handoff_service.attach_graph(graph)


async def build_container(  # noqa: PLR0913, PLR0915 - explicit composition root
    settings: Settings,
    *,
    clock: Clock | None = None,
    chat_model: ChatModelPort | None = None,
    embedder: EmbeddingsPort | None = None,
    knowledge: KnowledgeService | None = None,
    channels: Sequence[ChannelPort] | None = None,
    fake_script_paths: Sequence[str | Path] | None = None,
    fake_default_script: str | None = None,
    fake_strict: bool = False,
    auto_seed: bool = True,
    event_bus: InMemoryEventBus | None = None,
    transcriber: TranscriberPort | None = None,
    webjs_client: httpx.AsyncClient | None = None,
) -> Container:
    """Build every adapter and service the CLI/SDK/API need."""
    settings.home.mkdir(parents=True, exist_ok=True)
    upgrade(settings.database_path)
    engine = make_engine(settings.database_path)
    session_factory = make_session_factory(engine)
    if auto_seed and _needs_seed(session_factory):
        load_seed(session_factory)

    active_clock = clock or build_clock(settings)
    resolvers = ScriptContext(
        personas=SqlPersonaResolver(session_factory),
        appointments=SqlAppointmentResolver(session_factory, now=active_clock.now()),
    )
    if chat_model is None:
        scripts: Mapping[str, Script] | None = None
        if settings.model_provider == "fake" and not fake_script_paths:
            scripts = _bundled_scripts(resolvers)
            if fake_default_script is None:
                fake_default_script = "free"
        chat_model = build_chat_model(
            settings,
            fake_scripts=scripts,
            fake_script_paths=fake_script_paths,
            fake_default_script=fake_default_script,
            fake_strict=fake_strict,
            script_context=resolvers,
        )

    embedder_port = embedder or build_embedder(settings)
    knowledge_service = knowledge or build_knowledge_service(settings, embedder=embedder_port)
    await knowledge_service.ensure_indexes()

    facts = load_clinic_facts()
    media_service = MediaService(
        settings=settings,
        transcriber=transcriber or build_transcriber(settings),
        facts=facts,
        clock=active_clock,
    )
    patients = SqlPatientRepository(session_factory)
    appointments = SqlAppointmentRepository(session_factory)
    reminders = SqlReminderRepository(session_factory)
    conversations_repo = SqlConversationRepository(session_factory)
    approvals_repo = SqlApprovalRepository(session_factory)
    tickets = SqlTicketRepository(session_factory)
    identity_attempts = SqlIdentityAttemptRepository(session_factory)
    inbound_events = SqlInboundEventRepository(session_factory)
    outbox_repo = SqlOutboxRepository(session_factory)
    audit = HashChainedAuditLog(engine)
    traces = SqlTraceStore(session_factory)
    catalog = SqlCatalogRepository(session_factory)
    users = SqlUserRepository(session_factory)
    sessions = SqlSessionRepository(session_factory)
    eval_runs = SqlEvalRunRepository(session_factory)
    clinical = SqlClinicalRecordRepository(session_factory)
    settings_store = SqlSettingsStore(session_factory)

    prompt = render_filter_prompt(
        facts,
        now_local=active_clock.local_now(),
        verification_status="anonymous",
        summary="",
    )
    protected = await ProtectedIndexBuilder(session_factory).build()
    contacts = frozenset(
        {
            facts.contacts.whatsapp,
            facts.contacts.phone,
            facts.contacts.emergency,
            facts.contacts.email_citas,
            facts.contacts.email_privacidad,
            facts.contacts.website,
        }
    )
    output_filter = OutputFilter(protected, contacts, prompt, internal_document_shingles())

    bus = event_bus or InMemoryEventBus()
    if channels is None:
        default_channels: list[ChannelPort] = [SimulatorChannel()]
        if settings.webjs_enabled:
            default_channels.append(WebjsChannel(settings, active_clock, client=webjs_client))
        registry = ChannelRegistry(default_channels)
    else:
        registry = ChannelRegistry(list(channels))
    await registry.start_all()
    outbox = OutboxService(outbox_repo, registry, audit, active_clock, events=bus)
    webjs_channel = registry.get("webjs")
    if not isinstance(webjs_channel, WebjsChannel):
        webjs_channel = None
    handoff = HandoffService(
        tickets,
        conversations=conversations_repo,
        audit=audit,
        events=bus,
        outbox=outbox,
        outbox_repository=outbox_repo,
        clock=active_clock,
        chat_model=chat_model,
    )
    deps = GraphDeps(
        settings=settings,
        clock=active_clock,
        facts=facts,
        chat_model=chat_model,
        knowledge=knowledge_service,
        patients=patients,
        appointments=appointments,
        reminders=reminders,
        conversations=conversations_repo,
        approvals=approvals_repo,
        tickets=tickets,
        identity_attempts=identity_attempts,
        audit=audit,
        traces=traces,
        patients_service=PatientsService(patients),
        appointments_service=AppointmentsService(
            facts,
            appointments,
            reminders,
            reminder_lead_hours=settings.reminder_lead_hours,
        ),
        handoff_service=handoff,
        output_filter=output_filter,
        executor=ToolExecutor(),
    )
    checkpointer_cm = open_checkpointer(settings.checkpoints_path)
    saver = await checkpointer_cm.__aenter__()
    graph = build_graph(deps, checkpointer=saver)
    handoff.attach_graph(graph)

    scenario_map = _scenario_scripts()
    use_script = getattr(chat_model, "use_script", None)
    selector = None
    if callable(use_script):

        def selector(conversation_id: str, scenario_id: str) -> None:
            use_script(conversation_id, scenario_map.get(scenario_id, scenario_id))

    conversation_service = ConversationService(
        deps=deps,
        graph=graph,
        inbound_events=inbound_events,
        outbox=outbox,
        event_bus=bus,
        script_selector=selector,
        media_service=media_service,
    )
    approvals = ApprovalsService(approvals_repo, conversation_service, active_clock)
    reminders_service = RemindersService(
        deps,
        outbox=outbox,
        events=bus,
        channels=registry,
    )
    return Container(
        settings=settings,
        clock=active_clock,
        engine=engine,
        session_factory=session_factory,
        deps=deps,
        graph=graph,
        knowledge=knowledge_service,
        events=bus,
        channels=registry,
        conversation_service=conversation_service,
        approvals_service=approvals,
        reminders_service=reminders_service,
        reminder_scheduler=ReminderScheduler(
            reminders_service, interval_s=settings.reminder_interval_s
        ),
        approval_expiry_worker=ApprovalExpiryWorker(
            approvals, interval_s=settings.reminder_interval_s
        ),
        outbox_worker=OutboxWorker(outbox_repo, outbox, active_clock, interval_s=1.0),
        webjs_channel=webjs_channel,
        traces=traces,
        catalog=catalog,
        users=users,
        sessions=sessions,
        eval_runs=eval_runs,
        clinical=clinical,
        settings_store=settings_store,
        checkpointer_cm=checkpointer_cm,
        checkpointer=saver,
    )
