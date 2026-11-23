"""Reminder use cases: due scan, template rendering, delivery and skips (D23)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from clinic_whatsapp_agent.application.dto import (
    AuditEvent,
    Conversation,
    Message,
    Reminder,
)
from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.ports import ChannelRegistryPort, EventBusPort
from clinic_whatsapp_agent.application.services.appointments_service import (
    format_long_date,
)
from clinic_whatsapp_agent.application.services.outbox_service import OutboxService
from clinic_whatsapp_agent.domain.conversation import ConversationStateMachine
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    ConversationStatus,
)
from clinic_whatsapp_agent.domain.policy.output_filter import OutputContext
from clinic_whatsapp_agent.domain.text import digits_only
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = [
    "ReminderRun",
    "RemindersService",
    "render_reminder_text",
]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_TEMPLATE_NAME = "cita_recordatorio_24h"
_LATE_AFTER = timedelta(hours=6)
_OPEN_REPLY_WINDOW = timedelta(hours=72)


def render_reminder_text(
    appointment: Appointment,
    *,
    branch_name: str,
    tz: object,
) -> str:
    """Render the D23 reminder (date, hour and branch only; no P2 details)."""
    local = appointment.start_at.astimezone(tz)  # type: ignore[arg-type]
    return MSG.reminder_24h.format(
        fecha=format_long_date(local),
        hora=local.strftime("%H:%M"),
        sede=branch_name,
    )


@dataclass(frozen=True, slots=True)
class ReminderRun:
    """Outcome of one due scan (counts plus the delivered texts for the CLI)."""

    sent: int = 0
    skipped: int = 0
    sent_ids: tuple[str, ...] = ()
    skipped_ids: tuple[str, ...] = ()
    texts: tuple[str, ...] = field(default_factory=tuple)


class RemindersService:
    """Scan pending reminders, apply the skip rules and deliver one template."""

    def __init__(
        self,
        deps: GraphDeps,
        *,
        outbox: OutboxService,
        events: EventBusPort,
        channels: ChannelRegistryPort,
    ) -> None:
        self._deps = deps
        self._outbox = outbox
        self._events = events
        self._channels = channels

    @property
    def reply_window(self) -> timedelta:
        """How long a sent reminder accepts quick replies (D23)."""
        return _OPEN_REPLY_WINDOW

    async def run_due(self, *, now: datetime | None = None) -> ReminderRun:
        """Send every due reminder, skipping late, cancelled, past or opted-out rows."""
        moment = now or self._deps.clock.now()
        due = await self._deps.reminders.due(moment)
        sent_ids: list[str] = []
        skipped_ids: list[str] = []
        texts: list[str] = []
        for reminder in due:
            text = await self._deliver_or_skip(reminder, moment)
            if text is None:
                skipped_ids.append(reminder.id)
            else:
                sent_ids.append(reminder.id)
                texts.append(text)
        return ReminderRun(
            sent=len(sent_ids),
            skipped=len(skipped_ids),
            sent_ids=tuple(sent_ids),
            skipped_ids=tuple(skipped_ids),
            texts=tuple(texts),
        )

    async def _deliver_or_skip(  # noqa: PLR0911 - one early return per skip rule
        self, reminder: Reminder, now: datetime
    ) -> str | None:
        appointment = await self._deps.appointments.get(reminder.appointment_id)
        if appointment is None:
            await self._skip(reminder.id, "appointment_missing", now)
            return None
        if appointment.status is not AppointmentStatus.SCHEDULED:
            await self._skip(reminder.id, "appointment_not_scheduled", now)
            return None
        if appointment.start_at <= now:
            await self._skip(reminder.id, "appointment_past", now)
            return None
        if now - reminder.due_at > _LATE_AFTER:
            await self._skip(reminder.id, "late", now)
            return None
        patient = await self._deps.patients.get(appointment.patient_id)
        if patient is None:
            await self._skip(reminder.id, "patient_missing", now)
            return None
        if not patient.reminder_opt_in:
            await self._skip(reminder.id, "opted_out", now)
            return None

        channel_name = await self._select_channel()
        if channel_name is None:
            await self._skip(reminder.id, "channel_unavailable", now)
            return None
        external_chat_id = _external_chat_id(channel_name, patient.phone)
        conversation = await self._ensure_conversation(
            channel_name, external_chat_id, patient.id, patient.full_name, now
        )
        text = render_reminder_text(
            appointment,
            branch_name=self._deps.facts.branch(appointment.branch_code).name,
            tz=self._deps.facts.tz,
        )
        output_filter = self._deps.output_filter
        if output_filter is not None:
            verdict = output_filter.check(text, OutputContext(recipient_patient_id=patient.id))
            if not verdict.allowed:
                await self._deps.audit.append(
                    AuditEvent(
                        ts=now,
                        actor_type="system",
                        actor_id="reminders",
                        event="policy.blocked_output",
                        conversation_id=conversation.id,
                        details={"reasons": list(verdict.reasons)},
                    )
                )
                await self._deps.reminders.mark_failed(reminder.id, error="output_blocked")
                return None

        message_id = new_id("msg", now, _ID_RNG)
        await self._deps.conversations.add_message(
            Message(
                id=message_id,
                conversation_id=conversation.id,
                direction="out",
                sender="agent",
                kind="text",
                body=text,
                meta={
                    "reminder_id": reminder.id,
                    "template_name": _TEMPLATE_NAME,
                    "quick_replies": list(MSG.reminder_quick_replies),
                },
                created_at=now,
            )
        )
        item = await self._outbox.enqueue(
            conversation_id=conversation.id,
            channel=channel_name,
            external_chat_id=external_chat_id,
            text=text,
            quick_replies=MSG.reminder_quick_replies,
            idempotency_key=f"reminder:{reminder.id}",
            kind="template",
            template_name=_TEMPLATE_NAME,
        )
        delivered = await self._outbox.deliver_inline(item)
        await self._deps.reminders.mark_sent(reminder.id, at=now, conversation_id=conversation.id)
        await self._deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="system",
                actor_id="reminders",
                event="reminder.sent",
                conversation_id=conversation.id,
                target=reminder.id,
                details={
                    "appointment_id": appointment.id,
                    "channel": channel_name,
                    "delivered": delivered,
                },
            )
        )
        await self._events.publish(
            "reminder.sent",
            {
                "conversation_id": conversation.id,
                "reminder_id": reminder.id,
                "channel": channel_name,
            },
        )
        await self._deps.conversations.save(
            _with(
                conversation,
                status=conversation.status,
                patient_id=conversation.patient_id or patient.id,
                open_reminder_id=reminder.id,
                last_activity_at=now,
                unread_count=conversation.unread_count + 1,
                updated_at=now,
                last_message_preview=text[:140],
            ),
            now=now,
        )
        return text

    async def _select_channel(self) -> str | None:
        preference = self._deps.settings.reminder_channel
        if preference == "simulator":
            return "simulator" if self._channels.get("simulator") is not None else None
        if preference == "webjs":
            return "webjs" if self._channels.get("webjs") is not None else None
        webjs = self._channels.get("webjs")
        if webjs is not None:
            status = await webjs.status()
            if status.state == "ready":
                return "webjs"
        return "simulator" if self._channels.get("simulator") is not None else None

    async def _ensure_conversation(
        self,
        channel: str,
        external_chat_id: str,
        patient_id: str,
        display_name: str,
        now: datetime,
    ) -> Conversation:
        existing = await self._deps.conversations.get_by_chat(channel, external_chat_id)
        if existing is not None:
            if existing.status is ConversationStatus.CLOSED:
                reopened = ConversationStateMachine.transition(
                    existing.status, ConversationStatus.BOT
                )
                return _with(
                    existing,
                    status=reopened,
                    patient_id=existing.patient_id or patient_id,
                )
            return existing
        created = Conversation(
            id=new_id("conv", now, _ID_RNG),
            channel=channel,
            external_chat_id=external_chat_id,
            display_name=display_name,
            patient_id=patient_id,
            status=ConversationStatus.BOT,
            verification={},
            last_activity_at=now,
            created_at=now,
            updated_at=now,
        )
        stored = await self._deps.conversations.create(created, now=now)
        await self._deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="system",
                actor_id="reminders",
                event="conversation.created",
                conversation_id=stored.id,
                details={"channel": channel},
            )
        )
        return stored

    async def _skip(self, reminder_id: str, reason: str, now: datetime) -> None:
        await self._deps.reminders.mark_skipped(reminder_id, reason=reason)
        await self._deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="system",
                actor_id="reminders",
                event="reminder.skipped",
                target=reminder_id,
                details={"reason": reason},
            )
        )


def _external_chat_id(channel: str, phone: str) -> str:
    digits = digits_only(phone)
    if channel == "simulator":
        return f"sim:{digits}"
    return f"{digits}@c.us"


def _with(  # noqa: PLR0913 - explicit immutable copy of a conversation row
    conversation: Conversation,
    *,
    status: ConversationStatus,
    patient_id: str,
    open_reminder_id: str | None = None,
    last_activity_at: datetime | None = None,
    unread_count: int | None = None,
    updated_at: datetime | None = None,
    last_message_preview: str | None = None,
) -> Conversation:
    return Conversation(
        id=conversation.id,
        channel=conversation.channel,
        external_chat_id=conversation.external_chat_id,
        display_name=conversation.display_name,
        patient_id=patient_id,
        status=status,
        verification=conversation.verification,
        owner_user_id=conversation.owner_user_id,
        risk_score=conversation.risk_score,
        notice_sent_at=conversation.notice_sent_at,
        last_activity_at=last_activity_at or conversation.last_activity_at,
        unread_count=conversation.unread_count if unread_count is None else unread_count,
        open_reminder_id=(
            conversation.open_reminder_id if open_reminder_id is None else open_reminder_id
        ),
        scenario_id=conversation.scenario_id,
        metadata=conversation.metadata,
        created_at=conversation.created_at,
        updated_at=updated_at or conversation.updated_at,
        last_message_preview=last_message_preview
        if last_message_preview is not None
        else conversation.last_message_preview,
    )
