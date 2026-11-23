"""Full fake-model graph harness used by the T8 integration tests.

Builds a migrated + seeded database, deterministic ports, the two knowledge
indexes, the output filter and the compiled LangGraph with a real SQLite
checkpointer, so every test exercises the production wiring.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from zoneinfo import ZoneInfo

from langgraph.types import Command
from sqlalchemy.orm import Session

from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_whatsapp_agent.adapters.knowledge.retriever import SqliteHybridRetriever
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.adapters.llm.fake import FakeChatModelAdapter, ScriptRuntime
from clinic_whatsapp_agent.adapters.llm.scripts import Script, ScriptContext, load_script_text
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
    SqlConversationRepository,
    SqlIdentityAttemptRepository,
    SqlPatientRepository,
    SqlReminderRepository,
    SqlTicketRepository,
    SqlTraceStore,
)
from clinic_whatsapp_agent.adapters.persistence.seed import seed as load_seed
from clinic_whatsapp_agent.adapters.persistence.tables import AppointmentTable, PatientTable
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.application.graph.builder import (
    build_graph,
    internal_document_shingles,
    invoke_graph,
)
from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.graph.gate import ToolExecutor
from clinic_whatsapp_agent.application.graph.prompts import render_filter_prompt
from clinic_whatsapp_agent.application.graph.state import RunContext
from clinic_whatsapp_agent.application.graph.trace import new_run_context
from clinic_whatsapp_agent.application.services.appointments_service import AppointmentsService
from clinic_whatsapp_agent.application.services.handoff_service import HandoffService
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.application.services.patients_service import PatientsService
from clinic_whatsapp_agent.bootstrap import open_checkpointer
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.policy.output_filter import OutputFilter
from tests.support.builders import DbAppointmentResolver, DbPersonaResolver, clinic_now

__all__ = ["GraphHarness"]

_TZ = ZoneInfo("America/Guayaquil")


@dataclass
class _Run:
    context: RunContext
    output: Any


class GraphHarness:
    """One isolated full-stack graph instance for an integration test."""

    instances: ClassVar[list[GraphHarness]] = []

    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    @classmethod
    async def create(
        cls,
        tmp_path: Path,
        *,
        now: datetime | None = None,
        scripts: dict[str, str] | None = None,
        default_script: str = "default",
        seed_database: bool = True,
        settings_overrides: dict[str, Any] | None = None,
    ) -> GraphHarness:
        """Build a migrated, seeded database and compile the graph around it."""
        home = tmp_path / "home"
        home.mkdir(parents=True, exist_ok=True)
        settings = Settings(
            home=home,
            clock="frozen",
            model_provider="fake",
            embed_provider="fake",
            synthetic_data=True,
            **(settings_overrides or {}),
        )
        database = home / "clinic.sqlite"
        upgrade(database)
        engine = make_engine(database)
        session_factory = make_session_factory(engine)
        if seed_database:
            load_seed(session_factory)
        frozen = now or clinic_now()
        clock = FrozenClock(frozen)
        facts = load_clinic_facts()

        personas = DbPersonaResolver(session_factory)
        appointments_resolver = DbAppointmentResolver(session_factory, now=clock.now())
        context = ScriptContext(personas=personas, appointments=appointments_resolver)
        raw_scripts = scripts or {
            default_script: """
script_id: default
entries:
  - say: "Claro, con gusto le ayudo. ¿Desea agendar una cita?"
"""
        }
        loaded: dict[str, Script] = {}
        for script_id, text in raw_scripts.items():
            parsed = load_script_text(text, context=context, source=f"<{script_id}>")
            parsed = Script(script_id=script_id, entries=parsed.entries, source=parsed.source)
            loaded[script_id] = parsed
        runtime = ScriptRuntime(
            loaded,
            default_script=default_script,
            strict=True,
            context=context,
        )
        chat_model = FakeChatModelAdapter(runtime)

        patients = SqlPatientRepository(session_factory)
        appointments = SqlAppointmentRepository(session_factory)
        reminders = SqlReminderRepository(session_factory)
        conversations = SqlConversationRepository(session_factory)
        approvals = SqlApprovalRepository(session_factory)
        tickets = SqlTicketRepository(session_factory)
        identity_attempts = SqlIdentityAttemptRepository(session_factory)
        audit = HashChainedAuditLog(engine)
        traces = SqlTraceStore(session_factory)

        embedder = FakeEmbedder()
        knowledge = KnowledgeService(
            SqliteHybridRetriever(
                SqliteKnowledgeIndex(settings.knowledge_public_path),
                embedder,
                scope="public",
                k_final=settings.rag_top_k,
            ),
            SqliteHybridRetriever(
                SqliteKnowledgeIndex(settings.knowledge_operator_path),
                embedder,
                scope="operator",
                k_final=settings.rag_top_k,
            ),
            min_confidence=settings.rag_min_confidence,
        )
        await knowledge.ensure_indexes()

        prompt = render_filter_prompt(
            facts,
            now_local=clock.local_now(),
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
        output_filter = OutputFilter(
            protected,
            contacts,
            prompt,
            internal_document_shingles(),
        )
        executor = ToolExecutor()
        deps = GraphDeps(
            settings=settings,
            clock=clock,
            facts=facts,
            chat_model=chat_model,
            knowledge=knowledge,
            patients=patients,
            appointments=appointments,
            reminders=reminders,
            conversations=conversations,
            approvals=approvals,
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
            handoff_service=HandoffService(tickets),
            output_filter=output_filter,
            executor=executor,
        )
        checkpointer_cm = open_checkpointer(settings.checkpoints_path)
        saver = await checkpointer_cm.__aenter__()
        graph = build_graph(deps, checkpointer=saver)
        harness = cls(
            tmp_path=tmp_path,
            home=home,
            settings=settings,
            engine=engine,
            session_factory=session_factory,
            clock=clock,
            facts=facts,
            deps=deps,
            graph=graph,
            runtime=runtime,
            checkpointer_cm=checkpointer_cm,
            runs=[],
        )
        GraphHarness.instances.append(harness)
        return harness

    # ------------------------------------------------------------------ lifecycle
    async def close(self) -> None:
        """Close the checkpointer connection and the SQLAlchemy engine."""
        await self.checkpointer_cm.__aexit__(None, None, None)
        self.engine.dispose()

    def advance(self, delta: timedelta) -> None:
        """Advance the frozen clock (verification expiry, approval windows)."""
        self.clock.advance(delta)

    # ------------------------------------------------------------------ graph calls
    async def send(
        self,
        text: str,
        *,
        conversation_id: str = "conv_test",
        input_source: str = "text",
        input_kind: str = "text",
        quick_reply_action: str | None = None,
        chat_phone: str | None = None,
        scenario_id: str | None = None,
        open_reminder_id: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Any:
        """Run one inbound turn and persist its trace."""
        state: dict[str, Any] = {
            "conversation_id": conversation_id,
            "channel": "simulator",
            "chat_phone": chat_phone,
            "user_text": text,
            "input_source": input_source,
            "input_kind": input_kind,
            "quick_reply_action": quick_reply_action,
            "scenario_id": scenario_id,
            "open_reminder_id": open_reminder_id,
            **(extra or {}),
        }
        context = new_run_context(self.deps, conversation_id=conversation_id)
        output = await invoke_graph(
            self.graph, state, conversation_id=conversation_id, context=context
        )
        self.runs.append(_Run(context=context, output=output))
        return output

    async def resume(self, decision: dict[str, Any], *, conversation_id: str = "conv_test") -> Any:
        """Resume a pending interrupt with an operator decision."""
        context = new_run_context(self.deps, conversation_id=conversation_id)
        config = {"configurable": {"thread_id": conversation_id}}
        output = await self.graph.ainvoke(
            Command(resume=decision), config=config, context=context, version="v2"
        )
        await context.trace.save(self.deps.traces)
        self.runs.append(_Run(context=context, output=output))
        return output

    async def state(self, conversation_id: str = "conv_test") -> dict[str, Any]:
        """Return the checkpointed state for a conversation."""
        config = {"configurable": {"thread_id": conversation_id}}
        snapshot = await self.graph.aget_state(config)
        return dict(snapshot.values)

    # ------------------------------------------------------------------ assertions
    @staticmethod
    def reply(output: Any) -> str:
        """Return the final reply of a graph output."""
        return str((output.value or {}).get("reply") or "")

    async def audit_events(self) -> list[str]:
        """Return every audit event name in append order."""
        entries = await self.deps.audit.list(limit=500)
        return [entry.event for entry in entries]

    def patient(self, patient_id: str) -> Any:
        """Read a patient row synchronously through a fresh session."""
        with self.session_factory() as session:
            return session.get(PatientTable, patient_id)

    def appointment(self, appointment_id: str) -> Any:
        """Read an appointment row synchronously through a fresh session."""
        with self.session_factory() as session:
            return session.get(AppointmentTable, appointment_id)

    def session(self) -> Session:
        """Open a short-lived raw session for table assertions."""
        return self.session_factory()
