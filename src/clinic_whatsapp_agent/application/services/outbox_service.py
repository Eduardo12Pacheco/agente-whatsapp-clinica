"""Outbound queue: enqueue, inline simulator delivery and delivery audits (D14/S44)."""

from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from clinic_whatsapp_agent.application.dto import (
    AuditEvent,
    OutboundMessage,
    OutboxItem,
)
from clinic_whatsapp_agent.application.ports import (
    AuditLogPort,
    ChannelRegistryPort,
    Clock,
    EventBusPort,
    OutboxRepository,
)
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["OutboxService"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_RETRY_DELAYS_S = (1, 2, 4, 8, 16, 32)


class OutboxService:
    """Create outbox rows and deliver simulator messages inline."""

    def __init__(
        self,
        outbox: OutboxRepository,
        channels: ChannelRegistryPort,
        audit: AuditLogPort,
        clock: Clock,
        *,
        events: EventBusPort | None = None,
    ) -> None:
        self._outbox = outbox
        self._channels = channels
        self._audit = audit
        self._clock = clock
        self._events = events

    async def enqueue(  # noqa: PLR0913 - explicit outbound envelope
        self,
        *,
        conversation_id: str,
        channel: str,
        external_chat_id: str,
        text: str,
        quick_replies: tuple[str, ...] = (),
        idempotency_key: str | None = None,
        kind: str = "session",
        template_name: str | None = None,
    ) -> OutboxItem:
        """Persist one outbound message and return its queue row."""
        now = self._clock.now()
        item = OutboxItem(
            id=new_id("out", now, _ID_RNG),
            conversation_id=conversation_id,
            channel=channel,
            external_chat_id=external_chat_id,
            payload={
                "text": text,
                "quick_replies": list(quick_replies),
                "kind": kind,
                "template_name": template_name,
            },
            idempotency_key=idempotency_key or new_id("idem", now, _ID_RNG),
            status="pending",
            attempts=0,
            next_attempt_at=now,
            created_at=now,
        )
        return await self._outbox.enqueue(item)

    async def deliver_inline(self, item: OutboxItem) -> bool:
        """Deliver immediately when the target channel is in-process (simulator)."""
        channel = self._channels.get(item.channel)
        if channel is None:
            await self._fail(item, "channel_not_registered")
            return False
        if item.channel != "simulator" and not getattr(channel, "inline_delivery", False):
            return False
        return await self.deliver(item)

    async def deliver(self, item: OutboxItem) -> bool:
        """Send one outbox row through its channel and record the outcome.

        The outbox worker calls this for every non-inline channel, so retries,
        dead letters and audits follow exactly the same path as inline sends.
        """
        channel = self._channels.get(item.channel)
        if channel is None:
            await self._fail(item, "channel_not_registered")
            return False
        now = self._clock.now()
        payload = item.payload
        message = OutboundMessage(
            conversation_id=item.conversation_id,
            channel=item.channel,
            external_chat_id=item.external_chat_id,
            text=str(payload.get("text") or ""),
            quick_replies=tuple(str(value) for value in payload.get("quick_replies") or ()),
            kind="template" if payload.get("kind") == "template" else "session",
            template_name=str(payload["template_name"]) if payload.get("template_name") else None,
            idempotency_key=item.idempotency_key,
        )
        result = await channel.send(message)
        if result.ok:
            await self._outbox.mark_sent(item.id, now=now)
            await self._audit.append(
                AuditEvent(
                    ts=now,
                    actor_type="system",
                    actor_id="outbox",
                    event="outbox.sent",
                    conversation_id=item.conversation_id,
                    target=item.id,
                    details={"channel": item.channel},
                )
            )
            if self._events is not None:
                await self._events.publish(
                    "outbox.sent",
                    {
                        "conversation_id": item.conversation_id,
                        "message_id": item.id,
                        "channel": item.channel,
                    },
                )
            return True
        await self._fail(item, result.detail or "send_failed")
        return False

    async def _fail(self, item: OutboxItem, error: str) -> None:
        now = self._clock.now()
        attempts = item.attempts + 1
        redacted = redact_pii(error)
        if attempts >= len(_RETRY_DELAYS_S):
            await self._outbox.mark_dead(item.id, error=redacted)
            event = "outbox.dead_letter"
        else:
            delay = _RETRY_DELAYS_S[attempts - 1]
            await self._outbox.mark_retry(
                item.id, next_attempt_at=now + timedelta(seconds=delay), error=redacted
            )
            event = "outbox.failed"
        await self._audit.append(
            AuditEvent(
                ts=now,
                actor_type="system",
                actor_id="outbox",
                event=event,
                conversation_id=item.conversation_id,
                target=item.id,
                details={"error": redacted, "attempts": attempts},
            )
        )
        if self._events is not None and event == "outbox.dead_letter":
            await self._events.publish(
                "channel.status",
                {
                    "channel": item.channel,
                    "state": "dead_letter",
                    "conversation_id": item.conversation_id,
                    "message_id": item.id,
                },
            )

    @staticmethod
    def payload_of(item: OutboxItem) -> dict[str, Any]:
        """Return a defensive copy of the stored payload."""
        return dict(item.payload)
