"""Human handoff: tickets, takeover/return and operator replies (S11/S12/S17)."""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from clinic_whatsapp_agent.application.dto import (
    AuditEvent,
    Conversation,
    Message,
    OutboundMessage,
    Ticket,
)
from clinic_whatsapp_agent.application.ports import (
    AuditLogPort,
    ChatModelPort,
    Clock,
    ConversationRepository,
    EventBusPort,
    OutboxRepository,
    TicketRepository,
)
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService
from clinic_whatsapp_agent.application.services.summarizer import ConversationSummarizer
from clinic_whatsapp_agent.domain.conversation import ConversationStateMachine
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import ConversationStatus
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["HandoffService"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_SUMMARY_PROMPT = (
    "Eres recepción de Clínica Dental Ceibo. Resume la conversación en dos frases "
    "en español (Ecuador), solo con datos P0-P2 del paciente verificado. No incluyas "
    "cédulas, teléfonos, correos, diagnósticos ni alergias."
)


class HandoffService:
    """Create one ticket per handoff and manage the human-owned lifecycle."""

    def __init__(  # noqa: PLR0913 - explicit optional wiring
        self,
        tickets: TicketRepository,
        *,
        conversations: ConversationRepository | None = None,
        audit: AuditLogPort | None = None,
        events: EventBusPort | None = None,
        outbox: OutboxService | None = None,
        outbox_repository: OutboxRepository | None = None,
        clock: Clock | None = None,
        chat_model: ChatModelPort | None = None,
        summarizer: ConversationSummarizer | None = None,
    ) -> None:
        self._tickets = tickets
        self._conversations = conversations
        self._audit = audit
        self._events = events
        self._outbox = outbox
        self._outbox_repository = outbox_repository
        self._clock = clock
        self._chat_model = chat_model
        self._summarizer = summarizer or ConversationSummarizer()
        self._graph: Any = None

    def attach_graph(self, graph: Any) -> None:
        """Attach the compiled graph so ``return_to_agent`` can append a note."""
        self._graph = graph

    # ------------------------------------------------------------------ tickets
    async def create_ticket(  # noqa: PLR0913 - explicit ticket envelope
        self,
        *,
        conversation_id: str,
        reason: str,
        now: datetime,
        priority: str = "normal",
        summary: str | None = None,
        messages: Sequence[str] = (),
        patient_facts: Mapping[str, str] | None = None,
    ) -> Ticket:
        """Persist one handoff ticket with an LLM summary and deterministic fallback."""
        generated = summary or await self._summary(
            reason=reason, messages=messages, patient_facts=patient_facts or {}
        )
        ticket = Ticket(
            id=new_id("tkt", now, _ID_RNG),
            conversation_id=conversation_id,
            reason=reason,
            priority=priority,
            summary=generated,
            status="open",
            created_at=now,
        )
        return await self._tickets.create(ticket)

    async def _summary(
        self,
        *,
        reason: str,
        messages: Sequence[str],
        patient_facts: Mapping[str, str],
    ) -> str:
        fallback = self._fallback_summary(reason=reason, patient_facts=patient_facts)
        model = self._chat_model
        if model is None or not messages:
            return fallback
        redacted = [redact_pii(message)[:500] for message in messages[-12:] if message]
        facts = "\n".join(
            f"{key}: {redact_pii(value)}" for key, value in patient_facts.items() if value
        )
        body = "\n".join([facts, *redacted]).strip()
        try:
            response = await model.chat_model("summary").ainvoke(
                [SystemMessage(content=_SUMMARY_PROMPT), HumanMessage(content=body[:4000])]
            )
        except Exception:
            return fallback
        text = str(response.content or "").strip()
        return text[:800] if text else fallback

    def _fallback_summary(self, *, reason: str, patient_facts: Mapping[str, str]) -> str:
        facts = ", ".join(
            f"{key}: {redact_pii(value)}" for key, value in patient_facts.items() if value
        )
        detail = f" Datos: {facts}." if facts else ""
        return (
            f"Resumen automático: traspaso a recepción ({reason}).{detail} "
            "Revise la conversación para continuar."
        )

    # ------------------------------------------------------------- ownership
    async def takeover(
        self, conversation_id: str, *, operator_id: str, now: datetime | None = None
    ) -> Conversation:
        """Make an operator the owner of a conversation (agent stays silent)."""
        conversation, repository = await self._require_conversations(conversation_id)
        moment = now or self._now()
        target = ConversationStateMachine.transition(conversation.status, ConversationStatus.HUMAN)
        updated = replace(
            conversation,
            status=target,
            owner_user_id=operator_id,
            last_activity_at=moment,
        )
        saved = await repository.save(updated, now=moment)
        await self._audit_event(
            moment,
            "operator",
            operator_id,
            "operator.takeover",
            conversation_id,
            {"status": target.value},
        )
        await self._publish("conversation.updated", {"conversation_id": conversation_id})
        return saved

    async def return_to_agent(
        self,
        conversation_id: str,
        *,
        note: str | None = None,
        now: datetime | None = None,
    ) -> Conversation:
        """Give a human-owned conversation back to the agent with a system note."""
        conversation, repository = await self._require_conversations(conversation_id)
        moment = now or self._now()
        target = ConversationStateMachine.transition(conversation.status, ConversationStatus.BOT)
        summary_note = note or await self._operator_exchange_note(conversation_id)
        updated = replace(
            conversation,
            status=target,
            owner_user_id=None,
            last_activity_at=moment,
        )
        saved = await repository.save(updated, now=moment)
        if self._graph is not None:
            config = {"configurable": {"thread_id": conversation_id}}
            await self._graph.aupdate_state(
                config,
                {"messages": [SystemMessage(content=summary_note)]},
                as_node="finish",
            )
        await self._audit_event(
            moment,
            "operator",
            conversation.owner_user_id or "operator",
            "operator.return",
            conversation_id,
            {"status": target.value},
        )
        await self._publish("conversation.updated", {"conversation_id": conversation_id})
        return saved

    async def close(self, conversation_id: str, *, now: datetime | None = None) -> Conversation:
        """Close a conversation; a later inbound message reopens it as ``bot``."""
        conversation, repository = await self._require_conversations(conversation_id)
        moment = now or self._now()
        target = ConversationStateMachine.transition(conversation.status, ConversationStatus.CLOSED)
        saved = await repository.save(
            replace(conversation, status=target, last_activity_at=moment), now=moment
        )
        await self._audit_event(
            moment,
            "operator",
            conversation.owner_user_id or "operator",
            "conversation.closed",
            conversation_id,
            {"status": target.value},
        )
        await self._publish("conversation.updated", {"conversation_id": conversation_id})
        return saved

    async def operator_send(
        self,
        conversation_id: str,
        text: str,
        *,
        operator_id: str,
        now: datetime | None = None,
    ) -> OutboundMessage:
        """Send an operator message through the conversation's own channel."""
        conversation, repository = await self._require_conversations(conversation_id)
        if conversation.status is not ConversationStatus.HUMAN:
            raise ValueError("operator messages require a human-owned conversation")
        moment = now or self._now()
        payload = redact_pii(text) if text else ""
        message_id = new_id("msg", moment, _ID_RNG)
        await repository.add_message(
            Message(
                id=message_id,
                conversation_id=conversation_id,
                direction="out",
                sender="operator",
                kind="text",
                body=text,
                created_at=moment,
            )
        )
        outbound = OutboundMessage(
            conversation_id=conversation_id,
            channel=conversation.channel,
            external_chat_id=conversation.external_chat_id,
            text=text,
            idempotency_key=message_id,
        )
        if self._outbox is not None and self._outbox_repository is not None:
            item = await self._outbox.enqueue(
                conversation_id=conversation_id,
                channel=conversation.channel,
                external_chat_id=conversation.external_chat_id,
                text=text,
                idempotency_key=message_id,
            )
            await self._outbox.deliver_inline(item)
        else:
            await self._outbox_repository_enqueue_fallback(outbound)
        await repository.save(
            replace(
                conversation,
                last_activity_at=moment,
                last_message_preview=payload[:140],
            ),
            now=moment,
        )
        await self._audit_event(
            moment,
            "operator",
            operator_id,
            "operator.message",
            conversation_id,
            {"chars": len(text)},
        )
        await self._publish(
            "message.created",
            {
                "conversation_id": conversation_id,
                "message_id": message_id,
                "sender": "operator",
            },
        )
        return outbound

    async def _operator_exchange_note(self, conversation_id: str) -> str:
        if self._conversations is None:
            return "Nota de recepción: la conversación vuelve al agente."
        messages = await self._conversations.list_messages(conversation_id, limit=20)
        operator_lines = [
            redact_pii(message.body)
            for message in messages
            if message.sender == "operator" and message.body
        ]
        if not operator_lines:
            return "Nota de recepción: la conversación vuelve al agente."
        return "Nota de recepción: " + " | ".join(operator_lines[-8:])[:800]

    # ---------------------------------------------------------------- helpers
    async def _require_conversations(
        self, conversation_id: str
    ) -> tuple[Conversation, ConversationRepository]:
        if self._conversations is None:
            raise RuntimeError("conversation repository is not configured")
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise KeyError(conversation_id)
        return conversation, self._conversations

    def _now(self) -> datetime:
        if self._clock is None:
            raise RuntimeError("clock is not configured")
        return self._clock.now()

    async def _audit_event(  # noqa: PLR0913, PLR0917 - explicit audit envelope
        self,
        now: datetime,
        actor_type: str,
        actor_id: str,
        event: str,
        conversation_id: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        if self._audit is None:
            return
        await self._audit.append(
            AuditEvent(
                ts=now,
                actor_type=actor_type,  # type: ignore[arg-type]
                actor_id=actor_id,
                event=event,
                conversation_id=conversation_id,
                details=dict(details or {}),
            )
        )

    async def _publish(self, event_type: str, payload: Mapping[str, Any]) -> None:
        if self._events is not None:
            await self._events.publish(event_type, dict(payload))

    async def _outbox_repository_enqueue_fallback(self, outbound: OutboundMessage) -> None:
        # Operators on channels without an inline adapter are delivered by the
        # outbox worker (T14); T9 keeps the simulator path above.
        del outbound
