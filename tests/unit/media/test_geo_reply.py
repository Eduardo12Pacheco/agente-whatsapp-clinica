"""Location replies: nearest branch, distance and opening-hours state (D27/S49)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from clinic_whatsapp_agent.adapters.channels.simulator import simulator_attachment
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.application.dto import InboundMessage
from clinic_whatsapp_agent.application.facts import load_clinic_facts
from clinic_whatsapp_agent.application.services.media_service import MediaService
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.locale.es_EC import MSG

_TZ = ZoneInfo("America/Guayaquil")


def _service(tmp_path: Path, local_now: datetime) -> MediaService:
    return MediaService(
        settings=Settings(home=tmp_path),
        transcriber=FakeTranscriber(),
        facts=load_clinic_facts(),
        clock=FrozenClock(local_now.replace(tzinfo=_TZ)),
    )


def _location_message(preset_id: str) -> InboundMessage:
    attachment = simulator_attachment("location", preset_id)
    assert isinstance(attachment, dict)
    return InboundMessage(
        channel="simulator",
        external_chat_id="sim:593990001001",
        external_message_id="loc-1",
        sender_id="593990001001",
        text=None,
        kind="location",
        location=attachment["location"],  # type: ignore[arg-type]
        received_at=datetime(2026, 12, 1, 14, 0, tzinfo=UTC),
    )


async def test_location_near_samborondon_names_the_branch(tmp_path: Path) -> None:
    service = _service(tmp_path, datetime(2026, 12, 1, 9, 0))

    outcome = await service.resolve(
        _location_message("samborondon_cerca"), now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    )

    assert "Samborondón" in str(outcome.reply)
    assert outcome.meta["nearest"] == "SAM"
    assert float(str(outcome.meta["km_rounded"])) <= 1.0
    assert "08:00" in str(outcome.reply)
    assert "19:00" in str(outcome.reply)


async def test_location_far_away_still_returns_the_closest_branch(tmp_path: Path) -> None:
    service = _service(tmp_path, datetime(2026, 12, 1, 9, 0))

    outcome = await service.resolve(
        _location_message("lejos"), now=datetime(2026, 12, 1, 14, 0, tzinfo=UTC)
    )

    assert any(name in str(outcome.reply) for name in ("Urdesa", "Samborondón"))
    assert float(str(outcome.meta["km_rounded"])) > 100


async def test_location_on_sunday_says_closed(tmp_path: Path) -> None:
    service = _service(tmp_path, datetime(2026, 12, 6, 9, 0))

    outcome = await service.resolve(
        _location_message("urdesa_cerca"), now=datetime(2026, 12, 6, 14, 0, tzinfo=UTC)
    )

    assert str(outcome.reply).startswith("La sede más cercana")
    assert "cerrados" in str(outcome.reply)
    assert outcome.reply == MSG.location_closed.format(
        branch="Urdesa",
        address="Av. Ficticia 101 y Calle Demo, Urdesa Central",
        km=float(str(outcome.meta["km_rounded"])),
    )


async def test_location_on_a_holiday_says_closed(tmp_path: Path) -> None:
    service = _service(tmp_path, datetime(2026, 12, 25, 9, 0))

    outcome = await service.resolve(
        _location_message("urdesa_cerca"), now=datetime(2026, 12, 25, 14, 0, tzinfo=UTC)
    )

    assert "cerrados" in str(outcome.reply)
