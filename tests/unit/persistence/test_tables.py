"""S15: every column is classified, P3 only in clinical_records, P4 pinned."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

from clinic_whatsapp_agent.adapters.persistence.tables import Base

VALID_CLASSES = {"P0", "P1", "P2", "P3", "P4"}

P3_COLUMNS = {
    ("clinical_records", "allergies"),
    ("clinical_records", "treatment_plan"),
    ("clinical_records", "notes"),
    ("clinical_records", "last_diagnosis"),
}

P4_COLUMNS = {
    ("conversations", "id"),
    ("conversations", "channel"),
    ("conversations", "status"),
    ("conversations", "verification_json"),
    ("conversations", "owner_user_id"),
    ("conversations", "risk_score"),
    ("conversations", "notice_sent_at"),
    ("conversations", "last_activity_at"),
    ("conversations", "unread_count"),
    ("conversations", "open_reminder_id"),
    ("conversations", "scenario_id"),
    ("conversations", "metadata_json"),
    ("conversations", "created_at"),
    ("conversations", "updated_at"),
    ("messages", "id"),
    ("messages", "conversation_id"),
    ("messages", "direction"),
    ("messages", "sender"),
    ("messages", "kind"),
    ("messages", "meta_json"),
    ("messages", "external_id"),
    ("messages", "created_at"),
    ("inbound_events", "channel"),
    ("inbound_events", "external_id"),
    ("inbound_events", "conversation_id"),
    ("inbound_events", "created_at"),
    ("outbox", "id"),
    ("outbox", "conversation_id"),
    ("outbox", "channel"),
    ("outbox", "idempotency_key"),
    ("outbox", "status"),
    ("outbox", "attempts"),
    ("outbox", "next_attempt_at"),
    ("outbox", "last_error"),
    ("outbox", "created_at"),
    ("outbox", "sent_at"),
    ("approvals", "id"),
    ("approvals", "conversation_id"),
    ("approvals", "tool_call_id"),
    ("approvals", "tool"),
    ("approvals", "args_json"),
    ("approvals", "patient_id"),
    ("approvals", "risk"),
    ("approvals", "rule"),
    ("approvals", "status"),
    ("approvals", "reason"),
    ("approvals", "requested_at"),
    ("approvals", "expires_at"),
    ("approvals", "decided_by"),
    ("approvals", "decided_at"),
    ("tickets", "id"),
    ("tickets", "conversation_id"),
    ("tickets", "reason"),
    ("tickets", "priority"),
    ("tickets", "status"),
    ("tickets", "created_at"),
    ("tickets", "taken_by"),
    ("tickets", "closed_at"),
    ("identity_attempts", "id"),
    ("identity_attempts", "cedula_hash"),
    ("identity_attempts", "conversation_id"),
    ("identity_attempts", "at"),
    ("identity_attempts", "success"),
    ("audit_log", "seq"),
    ("audit_log", "ts"),
    ("audit_log", "actor_type"),
    ("audit_log", "actor_id"),
    ("audit_log", "event"),
    ("audit_log", "conversation_id"),
    ("audit_log", "target"),
    ("audit_log", "details"),
    ("audit_log", "prev_hash"),
    ("audit_log", "hash"),
    ("traces", "id"),
    ("traces", "conversation_id"),
    ("traces", "run_id"),
    ("traces", "started_at"),
    ("traces", "duration_ms"),
    ("traces", "status"),
    ("traces", "model"),
    ("traces", "input_tokens"),
    ("traces", "output_tokens"),
    ("traces", "steps_json"),
    ("traces", "policy_json"),
    ("users", "id"),
    ("users", "username"),
    ("users", "password_hash"),
    ("users", "role"),
    ("users", "disabled"),
    ("users", "created_at"),
    ("sessions", "token_hash"),
    ("sessions", "user_id"),
    ("sessions", "csrf_token"),
    ("sessions", "created_at"),
    ("sessions", "last_seen_at"),
    ("sessions", "expires_at"),
    ("eval_runs", "id"),
    ("eval_runs", "started_at"),
    ("eval_runs", "mode"),
    ("eval_runs", "model"),
    ("eval_runs", "summary_json"),
    ("eval_runs", "report_path"),
    ("settings_overrides", "key"),
    ("settings_overrides", "value"),
    ("settings_overrides", "updated_at"),
    ("settings_overrides", "updated_by"),
    ("app_state", "key"),
    ("app_state", "value"),
}


def _columns() -> dict[tuple[str, str], str]:
    return {
        (table.name, column.name): column.info.get("classification")
        for table in Base.metadata.tables.values()
        for column in table.columns
    }


def test_every_column_has_a_valid_classification_tag() -> None:
    untagged = [key for key, value in _columns().items() if value not in VALID_CLASSES]
    assert untagged == []


def test_p3_columns_only_exist_in_clinical_records() -> None:
    p3 = {key for key, value in _columns().items() if value == "P3"}
    assert p3 == P3_COLUMNS
    assert all(table == "clinical_records" for table, _ in p3)


def test_p4_columns_are_pinned_exactly() -> None:
    p4 = {key for key, value in _columns().items() if value == "P4"}
    assert p4 == P4_COLUMNS


def test_expected_unique_constraints_exist() -> None:
    unique_names = {
        constraint.name
        for table in Base.metadata.tables.values()
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert {
        "uq_conversations_chat",
        "uq_outbox_idempotency",
        "uq_approvals_call",
        "uq_reminders_appointment",
    } <= unique_names


def test_expected_indexes_exist() -> None:
    names = {
        index.name
        for table in Base.metadata.tables.values()
        for index in table.indexes
        if index.name
    }
    assert {
        "ix_conversations_status_updated",
        "ix_messages_conversation_created",
        "ix_appointments_patient_start",
        "ix_appointments_practitioner_start",
        "ix_audit_log_event",
        "ix_outbox_status_next",
        "ix_approvals_status_expires",
    } <= names
