"""Identity verification, lockout and brute-force protection (D11)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.text import digits_only

_MAX_ATTEMPTS = 3
_LOCK_MINUTES = 15
_IDLE_MINUTES = 30
_BRUTEFORCE_LIMIT = 5
_BRUTEFORCE_WINDOW = timedelta(hours=1)
_TARGET_LOCK = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class IdentityAttempt:
    """One verification attempt persisted for cross-conversation rate limiting."""

    cedula_hash: str
    conversation_id: str
    at: datetime
    success: bool


def cedula_hash(value: str) -> str:
    """Return the SHA-256 of the normalised cédula digits (never store the raw value)."""
    return hashlib.sha256(digits_only(value).encode("utf-8")).hexdigest()


def attempts_left(state: VerificationState, *, max_attempts: int = _MAX_ATTEMPTS) -> int:
    """Return how many verification attempts remain before lockout."""
    return max(0, max_attempts - state.failed_attempts)


def failure_result(state: VerificationState) -> dict[str, bool | int]:
    """Return the generic failure payload; it never reveals which factor failed."""
    return {"verified": False, "attempts_left": attempts_left(state)}


def record_failure(
    state: VerificationState,
    now: datetime,
    *,
    max_attempts: int = _MAX_ATTEMPTS,
    lock_minutes: int = _LOCK_MINUTES,
) -> tuple[VerificationState, bool]:
    """Record a failed attempt and lock the conversation on the third failure."""
    failures = state.failed_attempts + 1
    if failures >= max_attempts:
        locked = replace(
            state,
            status=VerificationStatus.LOCKED,
            failed_attempts=failures,
            locked_until=now + timedelta(minutes=lock_minutes),
        )
        return locked, True
    return replace(state, failed_attempts=failures), False


def record_success(
    state: VerificationState,
    patient_id: str,
    *,
    now: datetime,
    acting_as: ActingAs = ActingAs.SELF,
    guardian_cedula: str | None = None,
) -> VerificationState:
    """Grant verified status to the patient (or guardian-linked minor)."""
    return replace(
        state,
        status=VerificationStatus.VERIFIED,
        patient_id=patient_id,
        acting_as=acting_as,
        guardian_cedula=guardian_cedula,
        verified_at=now,
        last_activity_at=now,
        failed_attempts=0,
        locked_until=None,
    )


def is_verified(
    state: VerificationState, now: datetime, *, idle_minutes: int = _IDLE_MINUTES
) -> bool:
    """Return whether the session is verified and has not expired by inactivity."""
    if state.status is not VerificationStatus.VERIFIED:
        return False
    last_activity = state.last_activity_at
    return last_activity is None or now - last_activity <= timedelta(minutes=idle_minutes)


def is_locked(state: VerificationState, now: datetime) -> bool:
    """Return whether the conversation is currently in its lockout window."""
    if state.status is not VerificationStatus.LOCKED:
        return False
    return state.locked_until is None or now < state.locked_until


def expire(
    state: VerificationState, now: datetime, *, idle_minutes: int = _IDLE_MINUTES
) -> tuple[VerificationState, bool]:
    """Expire an idle verification or an elapsed lockout (returns whether it changed)."""
    if state.status is VerificationStatus.VERIFIED:
        last_activity = state.last_activity_at
        if last_activity is not None and now - last_activity > timedelta(minutes=idle_minutes):
            return replace(state, status=VerificationStatus.ANONYMOUS, patient_id=None), True
        return state, False
    if (
        state.status is VerificationStatus.LOCKED
        and state.locked_until is not None
        and now >= state.locked_until
    ):
        return (
            replace(
                state,
                status=VerificationStatus.ANONYMOUS,
                failed_attempts=0,
                locked_until=None,
            ),
            True,
        )
    return state, False


@dataclass(frozen=True, slots=True)
class BruteForceGuard:
    """Cross-conversation brute-force detector built from persisted attempts."""

    failures: int
    limited: bool

    @classmethod
    def from_attempts(
        cls,
        attempts: Iterable[IdentityAttempt],
        *,
        now: datetime,
        limit: int = _BRUTEFORCE_LIMIT,
        window: timedelta = _BRUTEFORCE_WINDOW,
    ) -> BruteForceGuard:
        """Count failed attempts for one cédula hash inside the sliding window."""
        recent = sum(
            1
            for attempt in attempts
            if not attempt.success and now - attempt.at <= window and attempt.at <= now
        )
        return cls(failures=recent, limited=recent >= limit)

    def lock_until(self, now: datetime) -> datetime:
        """Return the instant until which the target stays locked."""
        return now + _TARGET_LOCK


__all__ = [
    "BruteForceGuard",
    "IdentityAttempt",
    "attempts_left",
    "cedula_hash",
    "expire",
    "failure_result",
    "is_locked",
    "is_verified",
    "record_failure",
    "record_success",
]
