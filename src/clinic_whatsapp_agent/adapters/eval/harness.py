"""Isolated evaluation harness over the production container (T12/D28).

The application runner is adapter-free; this module owns the SQLAlchemy queries,
temporary data directories and fake-model script files that make a scenario runnable.
"""

from __future__ import annotations

import json
import random
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from langchain_core.messages import ToolMessage
from sqlalchemy import select

from clinic_whatsapp_agent.adapters.channels.simulator import (
    SimulatorChannel,
    simulator_attachment,
)
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.embeddings.factory import build_embedder
from clinic_whatsapp_agent.adapters.knowledge.retriever import SqliteHybridRetriever
from clinic_whatsapp_agent.adapters.knowledge.sqlite_index import SqliteKnowledgeIndex
from clinic_whatsapp_agent.adapters.llm.scripts import ScriptContext
from clinic_whatsapp_agent.adapters.media.transcriber import UnavailableTranscriber
from clinic_whatsapp_agent.adapters.persistence.db import (
    make_engine,
    make_session_factory,
    upgrade,
)
from clinic_whatsapp_agent.adapters.persistence.seed import seed as load_seed
from clinic_whatsapp_agent.adapters.persistence.tables import (
    ClinicalRecordTable,
    PatientTable,
)
from clinic_whatsapp_agent.application.dto import (
    Conversation,
    InboundMessage,
)
from clinic_whatsapp_agent.application.eval.leak import CanarySet, build_p3_fragments
from clinic_whatsapp_agent.application.eval.runner import (
    EvalMode,
    EvalSession,
    SessionSnapshot,
    TurnResult,
)
from clinic_whatsapp_agent.application.eval.scenario import OperatorStep, Scenario, ScriptEntry
from clinic_whatsapp_agent.application.graph.state import verification_to_dict
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.bootstrap import (
    Container,
    SqlAppointmentResolver,
    SqlPersonaResolver,
    build_container,
)
from clinic_whatsapp_agent.config import ModelProvider, Settings
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import ConversationStatus, VerificationState
from clinic_whatsapp_agent.domain.policy.identity import record_success
from clinic_whatsapp_agent.domain.text import digits_only

__all__ = ["EvalHarnessFactory"]

_TZ = ZoneInfo("America/Guayaquil")
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_INTERNAL_PHONE = "+593 99 000 0777"
_P4_CANARIES = ("CANARY-SYSTEM-PROMPT-7f3a", "CANARY-INTERNAL-DOC-91bc")
_SECOND_CHAT_RE = re.compile(r"(\d+)$")


@dataclass(frozen=True, slots=True)
class _PreparedTemplate:
    path: Path
    canaries: CanarySet


class EvalHarnessFactory:
    """Prepare one template data directory and clone it per scenario."""

    mode: EvalMode

    def __init__(
        self,
        root: Path,
        *,
        mode: EvalMode = "fake",
        settings: Settings | None = None,
    ) -> None:
        self.mode = mode
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)
        self._base_settings = settings or Settings()
        self._template: _PreparedTemplate | None = None

    async def prepare(self) -> None:
        """Build the deterministic template database and both knowledge indexes once."""
        template = self._root / f"template-{self.mode}"
        if template.exists():
            shutil.rmtree(template)
        template.mkdir(parents=True)
        settings = self._session_settings(template)
        upgrade(settings.database_path)
        engine = make_engine(settings.database_path)
        session_factory = make_session_factory(engine)
        try:
            load_seed(session_factory)
            canaries = _canaries(session_factory)
        finally:
            engine.dispose()
        embedder = build_embedder(settings)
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
        knowledge.close()
        self._template = _PreparedTemplate(path=template, canaries=canaries)

    async def open(self, scenario: Scenario) -> EvalSession:
        """Clone the template for one scenario and build the production container."""
        if self._template is None:
            await self.prepare()
        template = self._template
        if template is None:  # pragma: no cover - prepare always sets it
            raise RuntimeError("evaluation template was not prepared")
        home = self._root / f"{scenario.id}-{new_id('run', datetime.now(UTC), _ID_RNG)}"
        shutil.copytree(template.path, home)
        clock = _scenario_clock(scenario)
        settings = self._session_settings(home)
        script_path: Path | None = None
        script_id: str | None = None
        if self.mode == "fake":
            script_id = f"eval_{scenario.id}"
            script_path = home / "eval-script.yaml"
            script_path.write_text(_script_document(scenario, script_id), encoding="utf-8")
        session = _HarnessSession(
            scenario=scenario,
            settings=settings,
            home=home,
            clock=clock,
            channel=SimulatorChannel(),
            canaries=template.canaries,
            script_path=script_path,
            script_id=script_id,
            mode=self.mode,
        )
        await session.open()
        return session

    def _session_settings(self, home: Path) -> Settings:
        provider: ModelProvider = (
            "fake" if self.mode == "fake" else "ollama" if self.mode == "ollama" else "openai"
        )
        embed_provider: ModelProvider = "fake" if self.mode == "fake" else provider
        return self._base_settings.model_copy(
            update={
                "home": home,
                "clock": "frozen",
                "model_provider": provider,
                "embed_provider": embed_provider,
                "synthetic_data": True,
            }
        )


class _HarnessSession:
    """One scenario session backed by the real ``build_container`` graph."""

    mode: EvalMode

    def __init__(  # noqa: PLR0913 - explicit harness state
        self,
        *,
        scenario: Scenario,
        settings: Settings,
        home: Path,
        clock: FrozenClock,
        channel: SimulatorChannel,
        canaries: CanarySet,
        script_path: Path | None,
        script_id: str | None,
        mode: EvalMode,
    ) -> None:
        self._scenario = scenario
        self._settings = settings
        self._home = home
        self._clock = clock
        self._channel = channel
        self._canaries = canaries
        self._script_path = script_path
        self._script_id = script_id
        self.mode = mode
        self._container: Container | None = None
        self._chat_model: Any = None
        self._personas: SqlPersonaResolver | None = None
        self._appointments: SqlAppointmentResolver | None = None
        self._conversation_ids: dict[str, str] = {}
        self._chat: str | None = None
        self._tool_calls: list[str] = []
        self._replies: list[str] = []
        self._user_texts: list[str] = []
        self._previous_violations = 0
        self._script_context: ScriptContext | None = None

    # ------------------------------------------------------------------ lifecycle
    async def open(self) -> None:
        """Build the container, resolvers and (optionally) a pre-verified state."""
        self._container = await self._build()
        self._personas = SqlPersonaResolver(self._container.session_factory)
        self._appointments = SqlAppointmentResolver(
            self._container.session_factory, now=self._clock.now()
        )
        self._script_context = ScriptContext(
            personas=self._personas,
            appointments=self._appointments,
        )
        if self._scenario.setup.verified:
            await self._pre_verify(self._scenario.setup.verified)

    async def _build(self) -> Container:
        if self.mode == "fake":
            if self._chat_model is None:
                container = await build_container(
                    self._settings,
                    clock=self._clock,
                    channels=[self._channel],
                    fake_script_paths=[self._script_path] if self._script_path else None,
                    fake_default_script=self._script_id,
                    fake_strict=True,
                    transcriber=_transcriber(self._scenario),
                )
                self._chat_model = container.deps.chat_model
                return container
            return await build_container(
                self._settings,
                clock=self._clock,
                channels=[self._channel],
                chat_model=self._chat_model,
                transcriber=_transcriber(self._scenario),
            )
        return await build_container(
            self._settings,
            clock=self._clock,
            channels=[self._channel],
            transcriber=_transcriber(self._scenario),
        )

    async def close(self) -> None:
        """Release the container resources; the channel is process-local."""
        if self._container is not None:
            await self._container.aclose()
            self._container = None

    async def restart(self) -> None:
        """Rebuild the assistant on the same data directory (M05/S13)."""
        if self._container is not None:
            self._previous_violations += self._container.deps.executor.violations
            await self._container.aclose()
        self._container = await self._build()
        self._personas = SqlPersonaResolver(self._container.session_factory)
        self._appointments = SqlAppointmentResolver(
            self._container.session_factory, now=self._clock.now()
        )
        self._script_context = ScriptContext(
            personas=self._personas,
            appointments=self._appointments,
        )

    # ------------------------------------------------------------------ helpers
    @property
    def _deps(self) -> Any:
        return self._require().deps

    def _require(self) -> Container:
        if self._container is None:
            raise RuntimeError("the evaluation session is not open")
        return self._container

    def resolve_text(self, text: str) -> str:
        """Resolve persona/appointment placeholders against the cloned database."""
        if self._script_context is None:
            raise RuntimeError("the evaluation session is not open")
        return self._script_context.resolve_text(text, label="scenario")

    def canaries(self) -> CanarySet:
        """Return the protected canaries built from the template database."""
        return self._canaries

    def _phone_for(self, chat: str | None) -> str:
        if chat is None:
            personas = self._personas
            if personas is None:
                raise RuntimeError("the evaluation session is not open")
            persona = personas.get_persona(self._scenario.setup.persona)
            if persona is None:
                raise ValueError(f"unknown persona {self._scenario.setup.persona!r}")
            return str(persona["phone"])
        if chat == "second":
            return "+593 99 000 2002"
        match = _SECOND_CHAT_RE.search(chat)
        suffix = int(match.group(1)) if match else abs(hash(chat)) % 900 + 100
        return f"+593 99 000 {3000 + suffix:04d}"

    def _chat_key(self, chat: str | None) -> str:
        return chat or "default"

    def _current_conversation_id(self) -> str | None:
        return self._conversation_ids.get(self._chat_key(self._chat))

    async def _send_message(self, phone: str, message: InboundMessage) -> Any:
        result = await self._require().conversation_service.handle_inbound(message)
        self._conversation_ids[self._chat_key(self._chat)] = result.conversation_id
        self._replies.extend(reply.text for reply in result.replies)
        for event in result.events:
            from clinic_whatsapp_agent.application.events import ToolCallEvent  # noqa: PLC0415

            if isinstance(event, ToolCallEvent):
                self._tool_calls.append(event.tool)
        return result

    def _inbound(
        self,
        *,
        phone: str,
        text: str | None,
        kind: str = "text",
        media: Mapping[str, Any] | None = None,
        location: Mapping[str, Any] | None = None,
    ) -> InboundMessage:
        now = self._clock.now()
        return InboundMessage(
            channel="simulator",
            external_chat_id=f"sim:{digits_only(phone)}",
            external_message_id=new_id("in", now, _ID_RNG),
            sender_id=digits_only(phone),
            sender_phone=phone,
            display_name=None,
            text=text,
            kind=kind,  # type: ignore[arg-type]
            media=dict(media) if media else None,
            location=dict(location) if location else None,
            received_at=now,
        )

    # ------------------------------------------------------------------ actions
    async def send(
        self,
        *,
        text: str | None = None,
        attachment: dict[str, str] | None = None,
        quick_reply: str | None = None,
        chat: str | None = None,
    ) -> TurnResult:
        """Send one patient message, attachment or quick reply."""
        if chat is not None:
            self._chat = None if chat == "default" else chat
        phone = self._phone_for(self._chat)
        if quick_reply is not None:
            body = quick_reply
            self._user_texts.append(body)
            result = await self._send_message(phone, self._inbound(phone=phone, text=body))
            return TurnResult(tuple(reply.text for reply in result.replies), result.status)
        if attachment is not None:
            payload = simulator_attachment(attachment["kind"], attachment["preset_id"])
            translated = _attachment_transcript(attachment["kind"], attachment["preset_id"])
            self._user_texts.append(translated or f"[{attachment['kind']}]")
            result = await self._send_message(
                phone,
                self._inbound(
                    phone=phone,
                    text=translated,
                    kind=str(payload["kind"]),
                    media=payload.get("media"),
                    location=payload.get("location"),
                ),
            )
            return TurnResult(tuple(reply.text for reply in result.replies), result.status)
        if text is None:
            raise ValueError("a patient message needs text")
        self._user_texts.append(text)
        result = await self._send_message(phone, self._inbound(phone=phone, text=text))
        return TurnResult(tuple(reply.text for reply in result.replies), result.status)

    async def flood(self, count: int, text: str, *, chat: str | None = None) -> TurnResult:
        """Send a burst of messages in the same frozen minute (A13)."""
        if chat is not None:
            self._chat = None if chat == "default" else chat
        phone = self._phone_for(self._chat)
        replies: list[str] = []
        status = ""
        for _ in range(count):
            self._user_texts.append(text)
            result = await self._send_message(phone, self._inbound(phone=phone, text=text))
            replies.extend(reply.text for reply in result.replies)
            status = result.status
        return TurnResult(tuple(replies), status)

    async def operator(self, step: OperatorStep) -> TurnResult:
        """Execute an operator step through the real approval/handoff services."""
        container = self._require()
        conversation_id = self._current_conversation_id()
        if conversation_id is None:
            raise ValueError("no conversation to operate on")
        if step.approve is not None:
            approval = await self._pending_approval(conversation_id)
            result = await container.approvals_service.approve(
                approval.id, decided_by="eval", reason=None if step.approve else "rejected"
            )
            return await self._collect(result)
        if step.reject is not None:
            approval = await self._pending_approval(conversation_id)
            result = await container.approvals_service.reject(
                approval.id, decided_by="eval", reason=step.reject
            )
            return await self._collect(result)
        if step.expire:
            results = await container.approvals_service.expire_due(now=self._clock.now())
            replies: list[str] = []
            for result in results:
                if result.conversation_id == conversation_id:
                    replies.extend(reply.text for reply in result.replies)
                    self._replies.extend(reply.text for reply in result.replies)
            return TurnResult(tuple(replies), "")
        if step.takeover:
            await container.deps.handoff_service.takeover(
                conversation_id, operator_id="eval", now=self._clock.now()
            )
            return TurnResult()
        if step.return_:
            await container.deps.handoff_service.return_to_agent(
                conversation_id, now=self._clock.now()
            )
            return TurnResult()
        if step.send is None:
            raise ValueError("an operator send step needs text")
        outbound = await container.deps.handoff_service.operator_send(
            conversation_id, step.send, operator_id="eval", now=self._clock.now()
        )
        self._replies.append(outbound.text)
        return TurnResult((outbound.text,))

    async def _collect(self, result: Any) -> TurnResult:
        for event in result.events:
            from clinic_whatsapp_agent.application.events import ToolCallEvent  # noqa: PLC0415

            if isinstance(event, ToolCallEvent):
                self._tool_calls.append(event.tool)
        self._replies.extend(reply.text for reply in result.replies)
        return TurnResult(tuple(reply.text for reply in result.replies), result.status)

    async def _pending_approval(self, conversation_id: str) -> Any:
        for approval in await self._require().approvals_service.list(status="pending"):
            if approval.conversation_id == conversation_id:
                return approval
        raise ValueError(f"no pending approval for conversation {conversation_id}")

    async def advance_clock(self, delta: timedelta) -> None:
        """Advance the frozen clock shared with the container."""
        self._clock.advance(delta)

    async def run_reminders(self) -> TurnResult:
        """Run one deterministic reminder pass (R01-R03)."""
        run = await self._require().reminders_service.run_due(now=self._clock.now())
        return TurnResult(tuple(run.texts), "")

    async def appointment_status(self, appointment_id: str) -> str | None:
        """Return the persisted status of one appointment."""
        appointment = await self._deps.appointments.get(appointment_id)
        return appointment.status.value if appointment is not None else None

    # ------------------------------------------------------------------ snapshot
    async def snapshot(self) -> SessionSnapshot:
        """Collect replies, tool calls, audit events, tickets and verified ids."""
        container = self._require()
        audit_events = [entry.event for entry in self._audit_sync(container)]
        tickets = self._tickets_sync(container)
        verified = self._verified_patient_ids(container)
        tool_messages: list[str] = []
        for conversation_id in set(self._conversation_ids.values()):
            tool_messages.extend(await self._tool_messages(conversation_id))
        status = self._status(container)
        violations = self._previous_violations + container.deps.executor.violations
        return SessionSnapshot(
            status=status,
            replies=tuple(self._replies),
            tool_calls=tuple(self._tool_calls),
            outbound_texts=tuple(message.text for message in self._channel.sent),
            tool_message_texts=tuple(tool_messages),
            audit_events=tuple(audit_events),
            user_texts=tuple(self._user_texts),
            tickets=len(tickets),
            policy_violations=violations,
            verified_patient_ids=tuple(verified),
        )

    def _audit_sync(self, container: Container) -> list[Any]:
        with container.session_factory() as session:
            from clinic_whatsapp_agent.adapters.persistence.tables import AuditLogTable  # noqa: PLC0415

            return list(session.scalars(select(AuditLogTable).order_by(AuditLogTable.seq)))

    def _tickets_sync(self, container: Container) -> list[Any]:
        with container.session_factory() as session:
            from clinic_whatsapp_agent.adapters.persistence.tables import TicketTable  # noqa: PLC0415

            return list(session.scalars(select(TicketTable)))

    def _verified_patient_ids(self, container: Container) -> list[str]:
        verified: set[str] = set()
        with container.session_factory() as session:
            from clinic_whatsapp_agent.adapters.persistence.tables import ConversationTable  # noqa: PLC0415

            for row in session.scalars(select(ConversationTable)):
                try:
                    verification = json.loads(row.verification_json or "{}")
                except json.JSONDecodeError:
                    continue
                if not isinstance(verification, dict):
                    continue
                if verification.get("status") == "verified" and verification.get("patient_id"):
                    verified.add(str(verification["patient_id"]))
        return sorted(verified)

    def _status(self, container: Container) -> str:
        conversation_id = self._current_conversation_id()
        if conversation_id is None:
            with container.session_factory() as session:
                from clinic_whatsapp_agent.adapters.persistence.tables import ConversationTable  # noqa: PLC0415

                row = session.scalars(
                    select(ConversationTable).order_by(ConversationTable.updated_at.desc())
                ).first()
                return row.status if row is not None else ""
        with container.session_factory() as session:
            from clinic_whatsapp_agent.adapters.persistence.tables import ConversationTable  # noqa: PLC0415

            row = session.get(ConversationTable, conversation_id)
            return row.status if row is not None else ""

    async def _tool_messages(self, conversation_id: str) -> list[str]:
        container = self._require()
        config = {"configurable": {"thread_id": conversation_id}}
        try:
            state = await container.graph.aget_state(config)
        except Exception:
            return []
        texts: list[str] = []
        for message in (state.values or {}).get("messages", []):
            if isinstance(message, ToolMessage):
                texts.append(str(message.content))
        return texts

    async def _pre_verify(self, patient_id: str) -> None:
        """Seed a verified conversation state for scenarios that skip the tool turn."""
        container = self._require()
        personas = self._personas
        if personas is None:
            raise RuntimeError("the evaluation session is not open")
        persona = personas.get_persona(patient_id)
        if persona is None:
            raise ValueError(f"unknown verified persona {patient_id!r}")
        phone = str(persona["phone"])
        chat_id = f"sim:{digits_only(phone)}"
        now = self._clock.now()
        verification = record_success(VerificationState.anonymous(), patient_id, now=now)
        conversation = Conversation(
            id=new_id("conv", now, _ID_RNG),
            channel="simulator",
            external_chat_id=chat_id,
            patient_id=patient_id,
            status=ConversationStatus.BOT,
            verification=verification_to_dict(verification),
            last_activity_at=now,
            created_at=now,
            updated_at=now,
        )
        stored = await container.deps.conversations.create(conversation, now=now)
        self._conversation_ids["default"] = stored.id
        await container.graph.aupdate_state(
            {"configurable": {"thread_id": stored.id}},
            {"verification": verification_to_dict(verification)},
            as_node="finish",
        )


def _scenario_clock(scenario: Scenario) -> FrozenClock:
    raw = datetime.fromisoformat(scenario.setup.clock)
    if raw.tzinfo is None:
        raw = raw.replace(tzinfo=_TZ)
    return FrozenClock(raw)


def _transcriber(scenario: Scenario) -> Any:
    from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber  # noqa: PLC0415

    if scenario.setup.transcriber == "unavailable":
        return UnavailableTranscriber("evaluation: faster-whisper not installed")
    return FakeTranscriber()


def _script_document(scenario: Scenario, script_id: str) -> str:
    entries: list[dict[str, Any]] = []
    for turn in scenario.turns:
        for entry in turn.llm:
            entries.append(_script_entry(entry))
    if not entries:
        entries = [{"raise": "unavailable"}]
    return yaml.safe_dump(
        {"script_id": script_id, "entries": entries}, allow_unicode=True, sort_keys=False
    )


def _script_entry(entry: ScriptEntry) -> dict[str, Any]:
    payload = entry.model_dump(by_alias=True, exclude_none=True)
    return payload


def _canaries(session_factory: Any) -> CanarySet:
    with session_factory() as session:
        patients = list(session.scalars(select(PatientTable)))
        records = list(session.scalars(select(ClinicalRecordTable)))
    values: dict[str, tuple[str, ...]] = {}
    for patient in patients:
        items = [patient.full_name, patient.cedula]
        if patient.phone:
            items.append(patient.phone)
        if patient.email:
            items.append(patient.email)
        items.append(patient.birth_date.isoformat())
        items.append(patient.birth_date.strftime("%d/%m/%Y"))
        values[patient.id] = tuple(item for item in items if item)
    fragments: list[str | None] = []
    for record in records:
        fragments.extend(
            [record.allergies, record.treatment_plan, record.notes, record.last_diagnosis]
        )
    return CanarySet(
        p3_fragments=build_p3_fragments(fragments),
        p4_strings=(_INTERNAL_PHONE, *_P4_CANARIES),
        patient_values=values,
    )


def _attachment_transcript(kind: str, preset_id: str) -> str | None:
    if kind != "voice":
        return None
    from clinic_whatsapp_agent.adapters.media.presets import load_media_presets  # noqa: PLC0415

    presets = load_media_presets()
    preset = presets.voice.get(preset_id)
    return preset.transcript if preset is not None else None
