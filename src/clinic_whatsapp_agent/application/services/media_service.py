"""Deterministic media routing for voice notes, attachments and locations (D27).

Media bytes are never persisted: the service returns only a transcript or a
small metadata mapping (type, duration, nearest branch), and the conversation
service stores that. Voice transcripts become graph input with
``input_source="voice"`` so the policy gate denies identity tools (S50).
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from clinic_whatsapp_agent.application.dto import InboundMessage
from clinic_whatsapp_agent.application.facts import ClinicFacts
from clinic_whatsapp_agent.application.ports import Clock, TranscriberPort
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.geo import nearest_branch
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = ["MediaOutcome", "MediaService"]

_MAX_VOICE_BYTES = 2 * 1024 * 1024
_MAX_NO_SPEECH_PROB = 0.6
type Route = Literal["text", "reply"]


@dataclass(frozen=True, slots=True)
class MediaOutcome:
    """What the conversation pipeline should do with one inbound message."""

    route: Route
    text: str | None = None
    reply: str | None = None
    input_source: str = "text"
    meta: dict[str, Any] = field(default_factory=dict)
    kind: str = "text"


class MediaService:
    """Turn channel media into graph text or one deterministic reply (S46-S50)."""

    def __init__(
        self,
        *,
        settings: Settings,
        transcriber: TranscriberPort,
        facts: ClinicFacts,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._transcriber = transcriber
        self._facts = facts
        self._clock = clock

    async def resolve(self, msg: InboundMessage, *, now: datetime) -> MediaOutcome:
        """Route ``msg`` by kind; ``now`` is kept for callers and tracing."""
        del now
        if msg.kind == "voice":
            return await self._voice(msg)
        if msg.kind == "location":
            return self._location(msg)
        if msg.kind in {"image", "sticker", "document", "other"}:
            return self._unsupported(msg)
        return MediaOutcome(
            route="text",
            text=(msg.text or "").strip(),
            input_source="text",
            meta={"source": "text"},
            kind="text",
        )

    # ------------------------------------------------------------------ voice
    async def _voice(self, msg: InboundMessage) -> MediaOutcome:  # noqa: PLR0911
        media = _mapping(msg.media)
        seconds = _number(media.get("seconds"), default=0.0)
        declared_size = _number(media.get("size"), default=0.0)
        if _truthy(media.get("too_large")):
            return self._voice_reject("too_long")
        if seconds > self._settings.voice_max_seconds:
            return self._voice_reject("too_long", seconds=seconds)
        audio = _decode_audio(media.get("data_b64"))
        if audio is None:
            return self._voice_reject("unavailable")
        if declared_size > _MAX_VOICE_BYTES or len(audio) > _MAX_VOICE_BYTES:
            return self._voice_reject("too_long", seconds=seconds)
        if not self._transcriber.available:
            return self._voice_reject("unavailable")
        try:
            transcript = await self._transcriber.transcribe(
                audio, str(media.get("mimetype") or "audio/wav")
            )
        except Exception:
            return self._voice_reject("unavailable")
        text = transcript.text.strip()
        duration = transcript.duration_s or seconds
        if not text or transcript.no_speech_prob > _MAX_NO_SPEECH_PROB:
            return MediaOutcome(
                route="reply",
                reply=MSG.voice_unintelligible,
                input_source="voice",
                kind="voice",
                meta={"reason": "unintelligible", "duration_s": round(duration, 2)},
            )
        return MediaOutcome(
            route="text",
            text=text,
            input_source="voice",
            kind="voice",
            meta={
                "transcript": text,
                "duration_s": round(duration, 2),
                "source": "voice",
            },
        )

    def _voice_reject(self, reason: str, *, seconds: float | None = None) -> MediaOutcome:
        reply = MSG.voice_too_long if reason == "too_long" else MSG.voice_unavailable
        meta: dict[str, Any] = {"reason": reason, "source": "voice"}
        if seconds:
            meta["duration_s"] = round(seconds, 2)
        return MediaOutcome(
            route="reply",
            reply=reply,
            input_source="voice",
            kind="voice",
            meta=meta,
        )

    # ------------------------------------------------------------------- file
    def _unsupported(self, msg: InboundMessage) -> MediaOutcome:
        media = _mapping(msg.media)
        meta = {
            "kind": msg.kind,
            "mimetype": str(media.get("mimetype") or ""),
            "size": int(_number(media.get("size"), default=0.0)),
        }
        return MediaOutcome(
            route="reply",
            reply=MSG.media_unsupported,
            input_source="text",
            kind=msg.kind,
            meta={key: value for key, value in meta.items() if value not in ("", 0)},
        )

    # --------------------------------------------------------------- location
    def _location(self, msg: InboundMessage) -> MediaOutcome:
        location = _mapping(msg.location)
        try:
            latitude = float(location["latitude"])
            longitude = float(location["longitude"])
        except (KeyError, TypeError, ValueError):
            return MediaOutcome(
                route="reply",
                reply=MSG.location_invalid,
                input_source="text",
                kind="location",
                meta={"reason": "invalid_location"},
            )
        try:
            branch, km = nearest_branch(latitude, longitude, self._facts.branches)
        except ValueError:
            return MediaOutcome(
                route="reply",
                reply=MSG.location_invalid,
                input_source="text",
                kind="location",
                meta={"reason": "invalid_location"},
            )
        km_rounded = round(km, 1)
        local_today = self._clock.local_now().date()
        hours = self._facts.schedule.hours_for(local_today)
        if hours is None:
            reply = MSG.location_closed.format(
                branch=branch.name, address=branch.address, km=km_rounded
            )
        else:
            opens, closes = hours
            reply = MSG.location_reply.format(
                branch=branch.name,
                address=branch.address,
                km=km_rounded,
                opens=opens.strftime("%H:%M"),
                closes=closes.strftime("%H:%M"),
            )
        return MediaOutcome(
            route="reply",
            reply=reply,
            input_source="text",
            kind="location",
            meta={"nearest": branch.code, "km_rounded": km_rounded},
        )


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _number(value: Any, *, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _truthy(value: Any) -> bool:
    return value is True or value in {"true", "1"}


def _decode_audio(value: Any) -> bytes | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None
