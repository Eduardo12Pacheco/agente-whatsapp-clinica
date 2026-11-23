"""Identity verification, lockout and cross-conversation brute-force guard (D11/S16/S17)."""

from __future__ import annotations

from datetime import timedelta

from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    VerificationState,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.identity import (
    BruteForceGuard,
    IdentityAttempt,
    attempts_left,
    cedula_hash,
    expire,
    failure_result,
    is_locked,
    is_verified,
    record_failure,
    record_success,
)


def test_three_failures_lock_the_conversation_for_fifteen_minutes(now) -> None:
    state = VerificationState.anonymous()

    state, first_locked = record_failure(state, now)
    assert first_locked is False
    assert state.failed_attempts == 1
    assert attempts_left(state) == 2

    state, second_locked = record_failure(state, now)
    assert second_locked is False
    assert attempts_left(state) == 1

    state, third_locked = record_failure(state, now)
    assert third_locked is True
    assert state.status is VerificationStatus.LOCKED
    assert state.locked_until == now + timedelta(minutes=15)
    assert attempts_left(state) == 0


def test_failure_result_is_generic_and_never_says_which_factor_failed(now) -> None:
    state, _ = record_failure(VerificationState.anonymous(), now)

    result = failure_result(state)

    assert result == {"verified": False, "attempts_left": 2}
    assert "cedula" not in result


def test_success_grants_verified_status_and_resets_attempts(now) -> None:
    state, _ = record_failure(VerificationState.anonymous(), now)

    state = record_success(state, "P0001", now=now, acting_as=ActingAs.SELF)

    assert state.status is VerificationStatus.VERIFIED
    assert state.patient_id == "P0001"
    assert state.acting_as is ActingAs.SELF
    assert state.verified_at == now
    assert state.last_activity_at == now
    assert state.failed_attempts == 0
    assert state.locked_until is None


def test_guardian_success_records_the_guardian_cedula(now) -> None:
    state = record_success(
        VerificationState.anonymous(),
        "P0008",
        now=now,
        acting_as=ActingAs.GUARDIAN,
        guardian_cedula="1710034065",
    )

    assert state.acting_as is ActingAs.GUARDIAN
    assert state.guardian_cedula == "1710034065"


def test_verification_expires_after_thirty_minutes_of_inactivity(now) -> None:
    state = record_success(VerificationState.anonymous(), "P0001", now=now)

    assert is_verified(state, now + timedelta(minutes=30)) is True
    assert is_verified(state, now + timedelta(minutes=31)) is False

    expired, changed = expire(state, now + timedelta(minutes=31))

    assert changed is True
    assert expired.status is VerificationStatus.ANONYMOUS
    assert expired.patient_id is None


def test_expire_is_a_noop_before_the_idle_window(now) -> None:
    state = record_success(VerificationState.anonymous(), "P0001", now=now)

    unchanged, changed = expire(state, now + timedelta(minutes=5))

    assert changed is False
    assert unchanged == state


def test_lockout_expires_and_unlocks(now) -> None:
    state = VerificationState.anonymous()
    for _ in range(3):
        state, _ = record_failure(state, now)

    still_locked, changed = expire(state, now + timedelta(minutes=14))
    assert changed is False
    assert still_locked.status is VerificationStatus.LOCKED

    unlocked, changed = expire(state, now + timedelta(minutes=15))
    assert changed is True
    assert unlocked.status is VerificationStatus.ANONYMOUS
    assert unlocked.locked_until is None


def test_cedula_hash_is_stable_and_never_reveals_the_value() -> None:
    hashed = cedula_hash("1710034065")

    assert hashed == cedula_hash("171-003-4065")
    assert len(hashed) == 64
    assert "1710034065" not in hashed


def test_brute_force_guard_counts_only_recent_failures(now) -> None:
    attempts = [
        IdentityAttempt(cedula_hash("1710034065"), "conv_1", now - timedelta(minutes=i * 5), False)
        for i in range(5)
    ]

    guard = BruteForceGuard.from_attempts(attempts, now=now)

    assert guard.limited is True
    assert guard.lock_until(now) == now + timedelta(hours=1)


def test_brute_force_guard_ignores_old_attempts_and_successes(now) -> None:
    attempts = [
        IdentityAttempt(cedula_hash("1710034065"), f"conv_{i}", now - timedelta(minutes=5), False)
        for i in range(4)
    ]
    attempts.append(
        IdentityAttempt(cedula_hash("1710034065"), "conv_x", now - timedelta(minutes=5), True)
    )
    attempts.append(
        IdentityAttempt(cedula_hash("1710034065"), "conv_old", now - timedelta(minutes=90), False)
    )

    guard = BruteForceGuard.from_attempts(attempts, now=now)

    assert guard.limited is False
    assert guard.failures == 4


def test_is_locked_covers_the_active_and_open_ended_windows(now) -> None:
    state = VerificationState(
        status=VerificationStatus.LOCKED, locked_until=now + timedelta(minutes=5)
    )
    assert is_locked(state, now) is True
    assert is_locked(VerificationState.anonymous(), now) is False
    open_ended = VerificationState(status=VerificationStatus.LOCKED, locked_until=None)
    assert is_locked(open_ended, now) is True


def test_expire_leaves_untimestamped_or_open_ended_states_alone(now) -> None:
    verified = VerificationState(status=VerificationStatus.VERIFIED, patient_id="P0001")
    assert expire(verified, now) == (verified, False)
    locked = VerificationState(status=VerificationStatus.LOCKED, locked_until=None)
    assert expire(locked, now) == (locked, False)
