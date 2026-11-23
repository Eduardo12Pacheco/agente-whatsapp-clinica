"""Shared factories for the policy-layer unit tests."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Literal

import pytest

from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    Appointment,
    AppointmentStatus,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.engine import RegistrationState, SessionContext

GUAYAQUIL = timezone(timedelta(hours=-5))
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=GUAYAQUIL)


@pytest.fixture
def now() -> datetime:
    """A fixed aware clock (09:00 Guayaquil, the demo instant)."""
    return NOW


@pytest.fixture
def make_ctx(now: datetime) -> Callable[..., SessionContext]:
    """Build a :class:`SessionContext` with sensible defaults."""

    def _make(
        *,
        patient_id: str | None = "P0001",
        status: VerificationStatus = VerificationStatus.VERIFIED,
        locked: bool = False,
        input_source: Literal["text", "voice", "quick_reply"] = "text",
        registration: RegistrationState | None = None,
        acting_as: ActingAs = ActingAs.SELF,
        failed_attempts: int = 0,
        last_activity_at: datetime | None = None,
    ) -> SessionContext:
        verified = status is VerificationStatus.VERIFIED
        verification = VerificationState(
            status=status,
            patient_id=patient_id if verified else None,
            acting_as=acting_as if verified else None,
            verified_at=now if verified else None,
            last_activity_at=last_activity_at or (now if verified else None),
            failed_attempts=failed_attempts,
            locked_until=(
                now + timedelta(minutes=15) if status is VerificationStatus.LOCKED else None
            ),
        )
        return SessionContext(
            conversation_id="conv_test",
            now=now,
            verification=verification,
            locked=locked,
            input_source=input_source,
            registration=registration or RegistrationState(),
            channel_phone="+593990001001",
        )

    return _make


@pytest.fixture
def make_appointment(now: datetime) -> Callable[..., Appointment]:
    """Build an appointment relative to the frozen clock."""

    def _make(
        *,
        appointment_id: str = "APT0001",
        patient_id: str = "P0001",
        start_delta: timedelta = timedelta(days=2),
        status: AppointmentStatus = AppointmentStatus.SCHEDULED,
    ) -> Appointment:
        return Appointment(
            id=appointment_id,
            patient_id=patient_id,
            practitioner_id="D01",
            branch_code="URD",
            service_code="LIM",
            start_at=now + start_delta,
            duration_min=45,
            status=status,
            created_at=now - timedelta(days=3),
        )

    return _make
