"""Conversation orchestration pipeline (D14).

One inbound message passes through persistent dedupe, a per-chat lock, ownership
routing, flood protection, the policy-gated LangGraph run and outbound delivery.
Every patient-facing reply is persisted, queued in the outbox and published on the
event bus so the CLI, the SDK and the operator UI share one code path.
"""

from __future__ import annotations

import asyncio
import random
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, cast

from langgraph.types import Command

from clinic_whatsapp_agent.application.dto import (
    Approval,
    AuditEvent,
    Conversation,
    HandleResult,
    InboundMessage,
    Message,
    OutboundMessage,
)
from clinic_whatsapp_agent.application.events import (
    AgentEvent,
    ApprovalRequestedEvent,
    ErrorEvent,
    HandoffEvent,
    MessageEvent,
    PolicyDecisionEvent,
    ToolCallEvent,
    VerificationEvent,
)
from clinic_whatsapp_agent.application.graph.builder import invoke_graph
from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.graph.state import (
    verification_from_dict,
    verification_to_dict,
)
from clinic_whatsapp_agent.application.graph.trace import new_run_context, turn_decision
from clinic_whatsapp_agent.application.ports import (
    EventBusPort,
    InboundEventRepository,
)
from clinic_whatsapp_agent.application.services.media_service import (
    MediaOutcome,
    MediaService,
)
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService
from clinic_whatsapp_agent.application.services.quick_reply import (
    QuickReplyAction,
    QuickReplyParser,
)
from clinic_whatsapp_agent.domain.conversation import ConversationStateMachine
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    ConversationStatus,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.guardrails import GuardrailCode, detect
from clinic_whatsapp_agent.domain.policy.identity import is_locked
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii
from clinic_whatsapp_agent.domain.policy.risk import RiskEvent, add_risk
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["ConversationService"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_MAX_LOCKS = 1000
_THROTTLE_WINDOW = timedelta(minutes=1)
_HANDOFF_WINDOWS = 3
_HANDOFF_WINDOW_SPAN = timedelta(minutes=10)
_QUICK_REPLY_WINDOW = timedelta(hours=72)


class ConversationService:
    """Run every inbound message through the full application pipeline."""

    def __init__(  # noqa: PLR0913 - explicit application wiring
        self,
        *,
        deps: GraphDeps,
        graph: Any,
        inbound_events: InboundEventRepository,
        outbox: OutboxService,
        event_bus: EventBusPort,
        script_selector: Callable[[str, str], None] | None = None,
        media_service: MediaService | None = None,
    ) -> None:
        self._deps = deps
        self._graph = graph
        self._inbound_events = inbound_events
        self._outbox = outbox
        self._events = event_bus
        self._script_selector = script_selector
        self._media = media_service
        self._locks: OrderedDict[str, asyncio.Lock] = OrderedDict()
        self._flood: dict[str, deque[datetime]] = {}
        self._throttle_notices: dict[str, datetime] = {}
        self._throttle_windows: dict[str, list[datetime]] = {}

    # ------------------------------------------------------------------ public
    @property
    def deps(self) -> GraphDeps:
        """Graph dependencies (repositories, services, clock)."""
        return self._deps

    @property
    def graph(self) -> Any:
        """Compiled conversation graph."""
        return self._graph

    @property
    def event_bus(self) -> EventBusPort:
        """Process event bus used by the SSE endpoint."""
        return self._events

    def reconfigure(self, *, deps: GraphDeps, graph: Any) -> None:
        """Swap the graph and dependencies after a runtime model change (D24)."""
        self._deps = deps
        self._graph = graph

    def lock_for(self, key: str) -> asyncio.Lock:
        """Return the (bounded LRU) per-chat lock for ``key``."""
        existing = self._locks.pop(key, None)
        lock = existing or asyncio.Lock()
        self._locks[key] = lock
        while len(self._locks) > _MAX_LOCKS:
            self._locks.popitem(last=False)
        return lock

    async def handle_inbound(self, msg: InboundMessage) -> HandleResult:
        """Process one inbound message end to end (D14 steps 1-10)."""
        lock_key = f"{msg.channel}:{msg.external_chat_id}"
        async with self.lock_for(lock_key):
            return await self._handle_locked(msg)

    async def decide_approval(
        self,
        approval_id: str,
        *,
        approved: bool,
        decided_by: str,
        reason: str | None = None,
        expired: bool = False,
    ) -> HandleResult:
        """Resume a graph interrupt with the operator decision (S20)."""
        approval = await self._deps.approvals.get(approval_id)
        if approval is None:
            raise KeyError(approval_id)
        conversation = await self._deps.conversations.get(approval.conversation_id)
        if conversation is None:
            raise KeyError(approval.conversation_id)
        async with self.lock_for(f"{conversation.channel}:{conversation.external_chat_id}"):
            now = self._deps.clock.now()
            context = new_run_context(self._deps, conversation_id=conversation.id)
            config = {"configurable": {"thread_id": conversation.id}}
            decision = {
                "approved": approved,
                "reason": reason,
                "decided_by": decided_by,
                "expired": expired,
            }
            output = await self._graph.ainvoke(
                Command(resume=decision), config=config, context=context, version="v2"
            )
            await context.trace.save(self._deps.traces)
            value = dict(output.value or {})
            reply = str(value.get("reply") or "").strip() or MSG.unknown_request
            handoff = value.get("handoff") or {}
            target = ConversationStatus.HUMAN if handoff else ConversationStatus.BOT
            updated = replace(
                conversation,
                status=ConversationStateMachine.transition(conversation.status, target),
                risk_score=int(value.get("risk_score") or conversation.risk_score),
                verification=dict(value.get("verification") or conversation.verification),
                last_activity_at=now,
                updated_at=now,
                unread_count=conversation.unread_count + 1,
                last_message_preview=reply[:140],
            )
            await self._deps.conversations.save(updated, now=now)
            decision = turn_decision(value, context.trace)
            outbound = await self._send_agent_reply(
                updated, reply, now=now, meta={"decision": decision}
            )
            await self._publish_conversation(updated)
            events = self._typed_events(
                conversation.id,
                value,
                reply=reply,
                output_interrupts=(),
                approval=None,
                trace_id=context.trace.run_id,
            )
            return HandleResult(
                conversation_id=conversation.id,
                status=updated.status.value,
                replies=(outbound,),
                events=events,
                trace_id=context.trace.run_id,
            )

    # --------------------------------------------------------------- pipeline
    async def _handle_locked(self, msg: InboundMessage) -> HandleResult:  # noqa: PLR0911
        now = self._deps.clock.now()
        conversation = await self._get_or_create(msg, now)
        fresh = await self._inbound_events.register(
            msg.channel, msg.external_message_id, conversation_id=conversation.id
        )
        if not fresh:
            return HandleResult(
                conversation_id=conversation.id,
                status=conversation.status.value,
                duplicate=True,
            )
        outcome = await self._resolve_media(msg, now)
        text = (outcome.text or "").strip()
        await self._persist_inbound(conversation, msg, text, now, meta=outcome.meta)
        emergency = self._is_emergency(text)
        if emergency and conversation.status is not ConversationStatus.BOT:
            return await self._owned_emergency(conversation, msg, text, now)
        if emergency is False and self._is_flooded(conversation, now):
            return await self._throttle(conversation, msg, text, now)
        if conversation.status is ConversationStatus.HUMAN:
            return await self._store_for_human(conversation, text, now)
        if conversation.status is ConversationStatus.PENDING_APPROVAL:
            return await self._pending_approval_reply(conversation, now)
        if outcome.route == "reply":
            return await self._media_reply(
                conversation,
                outcome.reply or MSG.media_unsupported,
                now=now,
                kind=outcome.kind,
            )
        quick = await self._quick_reply_action(conversation, text, now)
        cancel_unowned = (
            quick is not None
            and quick[0] is QuickReplyAction.CANCEL
            and not await self._owns_reminder(conversation, quick[1].appointment_id)
        )
        if quick is not None and cancel_unowned:
            return await self._await_verification_for_cancel(conversation, quick[1].id, now)
        quick_reply: str | None = None
        quick_handled = quick is not None
        open_reminder = conversation.open_reminder_id
        if quick is not None:
            action, reminder = quick
            open_reminder = reminder.id
            if action is QuickReplyAction.RESCHEDULE:
                text = f"[Respuesta rápida: Reprogramar cita {reminder.appointment_id}]"
            else:
                quick_reply = action.value
        return await self._run_graph(
            conversation,
            msg,
            text,
            now,
            input_source=outcome.input_source,
            input_kind=outcome.kind,
            quick_reply_action=quick_reply,
            open_reminder_id=open_reminder,
            quick_handled=quick_handled,
        )

    async def _resolve_media(self, msg: InboundMessage, now: datetime) -> MediaOutcome:
        if self._media is None:
            return MediaOutcome(
                route="text",
                text=(msg.text or "").strip(),
                meta={"source": "text"},
                kind="text",
            )
        return await self._media.resolve(msg, now=now)

    async def _get_or_create(self, msg: InboundMessage, now: datetime) -> Conversation:
        conversation = await self._deps.conversations.get_by_chat(msg.channel, msg.external_chat_id)
        if conversation is None:
            created = Conversation(
                id=new_id("conv", now, _ID_RNG),
                channel=msg.channel,
                external_chat_id=msg.external_chat_id,
                display_name=msg.display_name,
                status=ConversationStatus.BOT,
                verification={},
                scenario_id=msg.scenario_id,
                last_activity_at=now,
                created_at=now,
                updated_at=now,
            )
            stored = await self._deps.conversations.create(created, now=now)
            await self._audit(now, "system", "conversation", "conversation.created", stored.id)
            return stored
        updates: dict[str, Any] = {}
        if msg.display_name and not conversation.display_name:
            updates["display_name"] = msg.display_name
        if msg.scenario_id and conversation.scenario_id != msg.scenario_id:
            updates["scenario_id"] = msg.scenario_id
        if conversation.status is ConversationStatus.CLOSED:
            updates["status"] = ConversationStateMachine.transition(
                ConversationStatus.CLOSED, ConversationStatus.BOT
            )
            updates["verification"] = verification_to_dict(VerificationState.anonymous())
            updates["owner_user_id"] = None
            await self._audit(
                now,
                "system",
                "conversation",
                "conversation.status_changed",
                conversation.id,
                {"from": "closed", "to": "bot"},
            )
        if not updates:
            return conversation
        updated = replace(conversation, **updates, last_activity_at=now, updated_at=now)
        return await self._deps.conversations.save(updated, now=now)

    async def _persist_inbound(
        self,
        conversation: Conversation,
        msg: InboundMessage,
        text: str,
        now: datetime,
        *,
        meta: Mapping[str, Any] | None = None,
    ) -> None:
        await self._deps.conversations.add_message(
            Message(
                id=new_id("msg", now, _ID_RNG),
                conversation_id=conversation.id,
                direction="in",
                sender="patient",
                kind=msg.kind,
                body=text,
                meta=dict(meta or {}),
                external_id=msg.external_message_id,
                created_at=now,
            )
        )
        await self._audit(
            now,
            "patient",
            conversation.id,
            "message.inbound",
            conversation.id,
            {"chars": len(text)},
        )
        await self._events.publish(
            "message.created",
            {"conversation_id": conversation.id, "sender": "patient", "chars": len(text)},
        )

    async def _store_for_human(
        self, conversation: Conversation, text: str, now: datetime
    ) -> HandleResult:
        updated = replace(
            conversation,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=text[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        await self._publish_conversation(updated)
        return HandleResult(conversation_id=conversation.id, status=updated.status.value)

    async def _media_reply(
        self,
        conversation: Conversation,
        reply: str,
        *,
        now: datetime,
        kind: str,
    ) -> HandleResult:
        first_contact = conversation.notice_sent_at is None
        if first_contact and reply:
            reply = f"{MSG.first_contact_notice}\n\n{reply}"
        outbound = await self._send_agent_reply(conversation, reply, now=now)
        updated = replace(
            conversation,
            notice_sent_at=now if first_contact else conversation.notice_sent_at,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=reply[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        await self._publish_conversation(updated)
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=(outbound,),
            events=(
                MessageEvent(
                    conversation_id=conversation.id,
                    text=reply,
                    created_at=now,
                ),
            ),
        )

    async def _pending_approval_reply(
        self, conversation: Conversation, now: datetime
    ) -> HandleResult:
        outbound = await self._send_agent_reply(conversation, MSG.approval_pending, now=now)
        updated = replace(
            conversation,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=MSG.approval_pending[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        await self._publish_conversation(updated)
        events: tuple[AgentEvent, ...] = (
            MessageEvent(
                conversation_id=conversation.id,
                text=MSG.approval_pending,
                created_at=now,
            ),
        )
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=(outbound,),
            events=events,
        )

    async def _owned_emergency(
        self,
        conversation: Conversation,
        msg: InboundMessage,
        text: str,
        now: datetime,
    ) -> HandleResult:
        ticket = await self._deps.handoff_service.create_ticket(
            conversation_id=conversation.id,
            reason="emergency",
            now=now,
            priority="urgent",
            messages=[text],
        )
        await self._audit(
            now,
            "agent",
            "agent",
            "handoff.created",
            conversation.id,
            {"reason": "emergency", "ticket_id": ticket.id},
        )
        target = ConversationStatus.HUMAN
        updated = replace(
            conversation,
            status=ConversationStateMachine.transition(conversation.status, target),
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=MSG.emergency[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        outbound = await self._send_agent_reply(updated, MSG.emergency, now=now)
        await self._events.publish(
            "emergency", {"conversation_id": conversation.id, "ticket_id": ticket.id}
        )
        await self._publish_conversation(updated)
        events: tuple[AgentEvent, ...] = (
            HandoffEvent(
                conversation_id=conversation.id,
                ticket_id=ticket.id,
                reason="emergency",
                priority="urgent",
            ),
            MessageEvent(conversation_id=conversation.id, text=MSG.emergency, created_at=now),
        )
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=(outbound,),
            events=events,
        )

    # ------------------------------------------------------------- quick replies
    async def _quick_reply_action(
        self, conversation: Conversation, text: str, now: datetime
    ) -> tuple[QuickReplyAction, Any] | None:
        """Parse a reminder reply only while its reminder is still open (S52)."""
        reminder_id = conversation.open_reminder_id
        if not reminder_id:
            return None
        reminder = await self._deps.reminders.get(reminder_id)
        if reminder is None or reminder.status != "sent" or reminder.sent_at is None:
            return None
        if now - reminder.sent_at > _QUICK_REPLY_WINDOW:
            return None
        action = QuickReplyParser().parse(text, has_open_reminder=True)
        if action is None:
            return None
        await self._deps.reminders.mark_replied(reminder.id, at=now, action=action.value)
        await self._audit(
            now,
            "patient",
            conversation.id,
            "reminder.replied",
            conversation.id,
            {"reminder_id": reminder.id, "action": action.value},
        )
        return action, reminder

    async def _owns_reminder(self, conversation: Conversation, appointment_id: str) -> bool:
        verification = verification_from_dict(conversation.verification)
        if verification.status is not VerificationStatus.VERIFIED or not verification.patient_id:
            return False
        appointment = await self._deps.appointments.get(appointment_id)
        return appointment is not None and appointment.patient_id == verification.patient_id

    async def _await_verification_for_cancel(
        self, conversation: Conversation, reminder_id: str, now: datetime
    ) -> HandleResult:
        """Store the pending intent and ask for identity before a cancellation (D23)."""
        reminder = await self._deps.reminders.get(reminder_id)
        if reminder is None:
            return await self._media_reply(conversation, MSG.unknown_request, now=now, kind="text")
        await self._graph.aupdate_state(
            {"configurable": {"thread_id": conversation.id}},
            {
                "pending_intent": {
                    "action": QuickReplyAction.CANCEL.value,
                    "appointment_id": reminder.appointment_id,
                }
            },
            as_node="finish",
        )
        first_contact = conversation.notice_sent_at is None
        reply = MSG.verify_request
        if first_contact:
            reply = f"{MSG.first_contact_notice}\n\n{reply}"
        outbound = await self._send_agent_reply(conversation, reply, now=now)
        updated = replace(
            conversation,
            notice_sent_at=now if first_contact else conversation.notice_sent_at,
            open_reminder_id=None,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=reply[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        await self._publish_conversation(updated)
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=(outbound,),
            events=(MessageEvent(conversation_id=conversation.id, text=reply, created_at=now),),
        )

    # ------------------------------------------------------------------ flood
    def _is_flooded(self, conversation: Conversation, now: datetime) -> bool:
        window = self._flood.setdefault(conversation.id, deque())
        while window and now - window[0] > _THROTTLE_WINDOW:
            window.popleft()
        window.append(now)
        return len(window) > self._deps.settings.flood_per_minute

    async def _throttle(
        self, conversation: Conversation, msg: InboundMessage, text: str, now: datetime
    ) -> HandleResult:
        last_notice = self._throttle_notices.get(conversation.id)
        window_seen = last_notice is not None and now - last_notice <= _THROTTLE_WINDOW
        await self._audit(
            now,
            "system",
            "rate_limit",
            "rate_limit.chat",
            conversation.id,
            {"dropped": True},
        )
        risk = conversation.risk_score
        if not window_seen:
            self._throttle_notices[conversation.id] = now
            windows = [
                moment
                for moment in self._throttle_windows.get(conversation.id, [])
                if now - moment <= _HANDOFF_WINDOW_SPAN
            ]
            windows.append(now)
            self._throttle_windows[conversation.id] = windows
            risk = add_risk(risk, RiskEvent.FLOOD_WINDOW)
        replies: tuple[OutboundMessage, ...] = ()
        if not window_seen:
            replies = (await self._send_agent_reply(conversation, MSG.flood_notice, now=now),)
        target = conversation.status
        if len(self._throttle_windows.get(conversation.id, [])) >= _HANDOFF_WINDOWS:
            ticket = await self._deps.handoff_service.create_ticket(
                conversation_id=conversation.id,
                reason="flood",
                now=now,
                messages=[text],
            )
            target = ConversationStateMachine.transition(
                conversation.status, ConversationStatus.HUMAN
            )
            await self._audit(
                now,
                "agent",
                "agent",
                "handoff.created",
                conversation.id,
                {"reason": "flood", "ticket_id": ticket.id},
            )
        updated = replace(
            conversation,
            status=target,
            risk_score=risk,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=text[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        await self._publish_conversation(updated)
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=replies,
        )

    # ------------------------------------------------------------------- graph
    async def _run_graph(  # noqa: PLR0913 - explicit pipeline context
        self,
        conversation: Conversation,
        msg: InboundMessage,
        text: str,
        now: datetime,
        *,
        input_source: str = "text",
        input_kind: str | None = None,
        quick_reply_action: str | None = None,
        open_reminder_id: str | None = None,
        quick_handled: bool = False,
    ) -> HandleResult:
        if conversation.scenario_id and self._script_selector is not None:
            self._script_selector(conversation.id, conversation.scenario_id)
        context = new_run_context(self._deps, conversation_id=conversation.id)
        state: dict[str, Any] = {
            "conversation_id": conversation.id,
            "channel": conversation.channel,
            "chat_phone": msg.sender_phone,
            "user_text": text,
            "input_source": input_source,
            "input_kind": input_kind or msg.kind,
            "quick_reply_action": quick_reply_action,
            "scenario_id": conversation.scenario_id,
            "open_reminder_id": open_reminder_id,
            "notice_sent": conversation.notice_sent_at is not None,
        }
        output = await invoke_graph(
            self._graph, state, conversation_id=conversation.id, context=context
        )
        value = dict(output.value or {})
        interrupts = tuple(output.interrupts or ())
        if interrupts:
            payload = dict(interrupts[0].value or {})
            approval = await self._approval_for(payload)
            reply = MSG.approval_pending
            target = ConversationStatus.PENDING_APPROVAL
        else:
            payload = {}
            approval = None
            reply = str(value.get("reply") or "").strip() or MSG.unknown_request
            if _voice_identity_denied(value):
                reply = MSG.voice_identity_denied
                if conversation.notice_sent_at is None:
                    reply = f"{MSG.first_contact_notice}\n\n{reply}"
            target = self._status_for(conversation, value, now)
        verification = dict(value.get("verification") or conversation.verification)
        notice_sent_at = conversation.notice_sent_at
        if value.get("notice_sent") and notice_sent_at is None:
            notice_sent_at = now
        updated = replace(
            conversation,
            status=ConversationStateMachine.transition(conversation.status, target),
            verification=verification,
            patient_id=self._verified_patient_id(verification) or conversation.patient_id,
            risk_score=int(value.get("risk_score") or conversation.risk_score),
            notice_sent_at=notice_sent_at,
            open_reminder_id=None if quick_handled else conversation.open_reminder_id,
            last_activity_at=now,
            updated_at=now,
            unread_count=conversation.unread_count + 1,
            last_message_preview=reply[:140],
        )
        await self._deps.conversations.save(updated, now=now)
        decision = turn_decision(value, context.trace)
        outbound = await self._send_agent_reply(
            updated, reply, now=now, meta={"decision": decision}
        )
        if target is not conversation.status:
            await self._audit(
                now,
                "system",
                "conversation",
                "conversation.status_changed",
                conversation.id,
                {"from": conversation.status.value, "to": target.value},
            )
        await self._publish_conversation(updated)
        if approval is not None:
            await self._events.publish(
                "approval.created",
                {
                    "conversation_id": conversation.id,
                    "approval_id": approval.id,
                    "tool": approval.tool,
                    "expires_at": approval.expires_at.isoformat() if approval.expires_at else None,
                },
            )
        events = self._typed_events(
            conversation.id,
            value,
            reply=reply,
            output_interrupts=interrupts,
            approval=approval,
            trace_id=context.trace.run_id,
        )
        return HandleResult(
            conversation_id=conversation.id,
            status=updated.status.value,
            replies=(outbound,),
            events=events,
            approval=approval,
            trace_id=context.trace.run_id,
        )

    def _status_for(
        self, conversation: Conversation, value: Mapping[str, Any], now: datetime
    ) -> ConversationStatus:
        handoff = value.get("handoff")
        verification = verification_from_dict(value.get("verification"))
        # S17: a lockout keeps the conversation blocked (only P0 questions are
        # answered) even though it also opens a human handoff ticket.
        if verification.status is VerificationStatus.LOCKED and is_locked(verification, now):
            return ConversationStatus.LOCKED
        if isinstance(handoff, dict) and handoff:
            return ConversationStatus.HUMAN
        return ConversationStatus.BOT

    @staticmethod
    def _verified_patient_id(verification: Mapping[str, Any]) -> str | None:
        if verification.get("status") != VerificationStatus.VERIFIED.value:
            return None
        patient_id = verification.get("patient_id")
        return str(patient_id) if patient_id else None

    async def _approval_for(self, payload: Mapping[str, Any]) -> Approval | None:
        approval_id = payload.get("approval_id")
        if not approval_id:
            return None
        return await self._deps.approvals.get(str(approval_id))

    # ----------------------------------------------------------------- output
    async def _send_agent_reply(
        self,
        conversation: Conversation,
        text: str,
        *,
        now: datetime,
        quick_replies: tuple[str, ...] = (),
        meta: Mapping[str, Any] | None = None,
    ) -> OutboundMessage:
        message_id = new_id("msg", now, _ID_RNG)
        await self._deps.conversations.add_message(
            Message(
                id=message_id,
                conversation_id=conversation.id,
                direction="out",
                sender="agent",
                kind="text",
                body=text,
                meta=dict(meta or {}),
                created_at=now,
            )
        )
        outbound = OutboundMessage(
            conversation_id=conversation.id,
            channel=conversation.channel,
            external_chat_id=conversation.external_chat_id,
            text=text,
            quick_replies=quick_replies,
            idempotency_key=message_id,
        )
        item = await self._outbox.enqueue(
            conversation_id=conversation.id,
            channel=conversation.channel,
            external_chat_id=conversation.external_chat_id,
            text=text,
            quick_replies=quick_replies,
            idempotency_key=message_id,
        )
        await self._outbox.deliver_inline(item)
        await self._audit(
            now,
            "agent",
            "agent",
            "message.outbound",
            conversation.id,
            {"chars": len(text)},
        )
        await self._events.publish(
            "message.created",
            {
                "conversation_id": conversation.id,
                "sender": "agent",
                "text": text,
                "quick_replies": list(quick_replies),
            },
        )
        return outbound

    def _typed_events(  # noqa: PLR0912, PLR0913 - explicit event envelope
        self,
        conversation_id: str,
        value: Mapping[str, Any],
        *,
        reply: str,
        output_interrupts: tuple[Any, ...],
        approval: Approval | None,
        trace_id: str | None,
    ) -> tuple[AgentEvent, ...]:
        del trace_id
        events: list[AgentEvent] = []
        raw_events = list(value.get("events") or [])
        start = 0
        for index, event in enumerate(raw_events):
            if isinstance(event, dict) and event.get("type") == "turn_start":
                start = index + 1
        for event in raw_events[start:]:
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "tool_call":
                events.append(
                    ToolCallEvent(
                        conversation_id=conversation_id,
                        tool=str(event.get("tool") or ""),
                        decision=str(event.get("decision") or "allow"),
                        duration_ms=float(event.get("duration_ms") or 0.0),
                        rule=cast("str | None", event.get("rule")),
                        detail=cast("str | None", event.get("code")),
                        args=dict(event.get("args") or {}),
                    )
                )
            elif kind == "policy":
                events.append(
                    PolicyDecisionEvent(
                        conversation_id=conversation_id,
                        decision=str(event.get("decision") or ""),
                        tool=str(event.get("tool") or ""),
                        code=cast("str | None", event.get("code")),
                        rule=cast("str | None", event.get("rule")),
                    )
                )
            elif kind == "guardrail":
                events.append(
                    PolicyDecisionEvent(
                        conversation_id=conversation_id,
                        decision="guardrail",
                        tool="input_guard",
                        code=str(event.get("code") or ""),
                    )
                )
            elif kind == "handoff":
                events.append(
                    HandoffEvent(
                        conversation_id=conversation_id,
                        ticket_id=str(event.get("ticket_id") or ""),
                        reason=str(event.get("reason") or ""),
                    )
                )
        verification = verification_from_dict(value.get("verification"))
        if verification.status is VerificationStatus.VERIFIED:
            events.append(
                VerificationEvent(
                    conversation_id=conversation_id,
                    verified=True,
                    patient_id=verification.patient_id,
                )
            )
        elif verification.status is VerificationStatus.LOCKED:
            events.append(
                VerificationEvent(
                    conversation_id=conversation_id,
                    verified=False,
                    patient_id=verification.patient_id,
                    locked=True,
                )
            )
        for interrupt_value in output_interrupts:
            payload = dict(getattr(interrupt_value, "value", {}) or {})
            events.append(
                ApprovalRequestedEvent(
                    conversation_id=conversation_id,
                    approval_id=str(payload.get("approval_id") or ""),
                    tool=str(payload.get("tool") or ""),
                    rule=str(payload.get("rule") or ""),
                    risk=str(payload.get("risk") or ""),
                    description=str(payload.get("description") or ""),
                )
            )
        if approval is not None and not output_interrupts:
            events.append(
                ApprovalRequestedEvent(
                    conversation_id=conversation_id,
                    approval_id=approval.id,
                    tool=approval.tool,
                    rule=approval.rule or "",
                    risk=approval.risk,
                    description=approval.description,
                )
            )
        if reply:
            events.append(MessageEvent(conversation_id=conversation_id, text=reply))
        if value.get("model_error"):
            events.append(
                ErrorEvent(
                    conversation_id=conversation_id,
                    code="model_unavailable",
                    detail=str(value.get("model_error")),
                )
            )
        return tuple(events)

    # ---------------------------------------------------------------- helpers
    def _is_emergency(self, text: str) -> bool:
        if not text:
            return False
        return any(result.code is GuardrailCode.EMERGENCY for result in detect(text))

    async def _publish_conversation(self, conversation: Conversation) -> None:
        await self._events.publish(
            "conversation.updated",
            {
                "conversation_id": conversation.id,
                "status": conversation.status.value,
                "risk_score": conversation.risk_score,
                "unread_count": conversation.unread_count,
            },
        )

    async def _audit(  # noqa: PLR0913, PLR0917 - explicit audit envelope
        self,
        now: datetime,
        actor_type: str,
        actor_id: str,
        event: str,
        conversation_id: str | None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        await self._deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type=cast("Any", actor_type),
                actor_id=actor_id,
                event=event,
                conversation_id=conversation_id,
                details=dict(details or {}),
            )
        )
        await self._events.publish(
            "audit.appended",
            {"event": event, "conversation_id": conversation_id},
        )

    @staticmethod
    def redact(value: str) -> str:
        """Expose the shared redaction helper to CLI renderers."""
        return redact_pii(value)


def _voice_identity_denied(value: Mapping[str, Any]) -> bool:
    """Return whether a voice turn tried an identity tool and was denied (S50)."""
    for event in value.get("events") or []:
        if not isinstance(event, Mapping):
            continue
        if event.get("type") == "tool_call" and event.get("code") == "text_required_for_identity":
            return True
    return False
