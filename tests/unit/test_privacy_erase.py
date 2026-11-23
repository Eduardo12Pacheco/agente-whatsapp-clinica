"""T5/S36: privacy erase anonymises P1-P3, cancels future appointments and audits."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.cli.main import app as cli_app
from clinic_whatsapp_agent.adapters.persistence.audit import HashChainedAuditLog
from clinic_whatsapp_agent.adapters.persistence.db import make_engine
from clinic_whatsapp_agent.adapters.persistence.privacy import SqlPatientEraser
from clinic_whatsapp_agent.adapters.persistence.protected_index import ProtectedIndexBuilder
from clinic_whatsapp_agent.adapters.persistence.tables import (
    AppointmentTable,
    Base,
    ClinicalRecordTable,
    ConversationTable,
    MessageTable,
    OutboxTable,
    PatientTable,
    ReminderTable,
    TicketTable,
)
from clinic_whatsapp_agent.application.services.privacy_service import PrivacyService
from clinic_whatsapp_agent.domain.text import digits_only, normalize

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _sensitive_values(session: Session, patient_id: str) -> tuple[list[str], list[str]]:
    patient = session.get(PatientTable, patient_id)
    assert patient is not None
    clinical = session.scalar(
        select(ClinicalRecordTable).where(ClinicalRecordTable.patient_id == patient_id)
    )
    assert clinical is not None
    p1_values = [
        patient.full_name,
        patient.cedula,
        patient.phone or "",
        patient.email or "",
    ]
    p3_values = [
        clinical.allergies,
        clinical.treatment_plan,
        clinical.notes,
        clinical.last_diagnosis,
    ]
    return [value for value in p1_values if value], [value for value in p3_values if value]


def _add_conversation_artifacts(session: Session, patient_id: str, sensitive: list[str]) -> str:
    patient = session.get(PatientTable, patient_id)
    assert patient is not None
    conversation_id = f"conv_{patient_id.lower()}"
    session.add(
        ConversationTable(
            id=conversation_id,
            channel="simulator",
            external_chat_id=patient.phone or "",
            display_name=patient.full_name,
            patient_id=patient_id,
            status="bot",
            verification_json="{}",
            owner_user_id=None,
            risk_score=0,
            notice_sent_at=None,
            last_activity_at=NOW,
            unread_count=0,
            open_reminder_id=None,
            scenario_id=None,
            metadata_json=json.dumps({"owner": patient.full_name}),
            created_at=NOW,
            updated_at=NOW,
            last_message_preview=sensitive[0],
        )
    )
    session.add(
        MessageTable(
            id=f"msg_{patient_id.lower()}",
            conversation_id=conversation_id,
            direction="in",
            sender="patient",
            kind="text",
            body=" ".join(sensitive),
            meta_json=json.dumps({"phone": patient.phone, "name": patient.full_name}),
            external_id=None,
            created_at=NOW,
        )
    )
    session.add(
        TicketTable(
            id="tkt_privacy",
            conversation_id=conversation_id,
            reason="human_request",
            priority="normal",
            summary=" ".join(sensitive[:4]),
            status="open",
            created_at=NOW,
        )
    )
    session.add(
        OutboxTable(
            id="out_privacy",
            conversation_id=conversation_id,
            channel="simulator",
            external_chat_id=patient.phone or "",
            payload_json=json.dumps({"text": " ".join(sensitive[:4])}),
            idempotency_key="privacy-test",
            status="pending",
            attempts=0,
            created_at=NOW,
        )
    )
    session.commit()
    return conversation_id


def _all_text_columns(session: Session) -> list[str]:
    values: list[str] = []
    for table in Base.metadata.sorted_tables:
        for row in session.execute(select(table)).mappings():
            for value in row.values():
                if isinstance(value, str):
                    values.append(value)
    return values


async def test_erase_removes_p1_p3_and_cancels_future_appointments(
    seeded: tuple[Engine, sessionmaker[Session]],
) -> None:
    engine, session_factory = seeded
    with session_factory() as session:
        sensitive_p1, sensitive_p3 = _sensitive_values(session, "P0003")
        conversation_id = _add_conversation_artifacts(
            session, "P0003", [*sensitive_p1, *sensitive_p3]
        )
        remaining_before = [
            value
            for value in _all_text_columns(session)
            if any(secret in value for secret in sensitive_p1)
        ]
    assert remaining_before

    audit = HashChainedAuditLog(engine)
    service = PrivacyService(SqlPatientEraser(session_factory), audit)
    outcome = await service.erase("P0003", now=NOW, actor_id="cli")
    assert outcome.existed is True
    assert outcome.cancelled_appointments >= 1
    assert outcome.anonymised_conversations == 1
    assert outcome.anonymised_messages == 1

    with session_factory() as session:
        texts = _all_text_columns(session)
        for secret in sensitive_p1:
            assert not any(secret in text for text in texts), secret
        for secret in sensitive_p3:
            assert not any(
                secret in text
                for text in texts
                if text in {conversation_id} or conversation_id in text
            ), secret
        patient = session.get(PatientTable, "P0003")
        assert patient is not None
        assert patient.full_name == "[anonimizado]"
        assert patient.cedula == "ERASED-P0003"
        assert patient.phone is None
        assert patient.email is None
        assert patient.guardian_name is None
        assert patient.erased_at is not None
        clinical = session.scalar(
            select(ClinicalRecordTable).where(ClinicalRecordTable.patient_id == "P0003")
        )
        assert clinical is not None
        assert {
            clinical.allergies,
            clinical.treatment_plan,
            clinical.notes,
            clinical.last_diagnosis,
        } == {"[eliminado]"}
        future = session.scalars(
            select(AppointmentTable).where(
                AppointmentTable.patient_id == "P0003",
                AppointmentTable.status == "scheduled",
                AppointmentTable.start_at >= NOW,
            )
        ).all()
        assert future == []
        reminders = session.scalars(
            select(ReminderTable).where(ReminderTable.status == "pending")
        ).all()
        assert all(
            reminder.appointment_id not in {row.id for row in future} for reminder in reminders
        )
        conversation = session.get(ConversationTable, conversation_id)
        assert conversation is not None
        assert conversation.display_name == "[anonimizado]"
        assert conversation.external_chat_id.startswith("erased-")
        assert conversation.last_message_preview is None
        message = session.scalar(
            select(MessageTable).where(MessageTable.conversation_id == conversation_id)
        )
        assert message is not None
        assert message.body == "[eliminado]"
        assert message.meta_json == "{}"

    status = await audit.verify()
    assert status.ok is True
    events = await audit.list(event="privacy.erased")
    assert len(events) == 1
    assert events[0].target == "P0003"
    assert events[0].details == {"patient_id": "P0003"}


async def test_protected_index_rebuilds_without_erased_values(
    seeded: tuple[Engine, sessionmaker[Session]],
) -> None:
    engine, session_factory = seeded
    builder = ProtectedIndexBuilder(session_factory)
    before = await builder.build()
    assert "P0003" in before.patients
    with session_factory() as session:
        patient = session.get(PatientTable, "P0003")
        assert patient is not None
        original_name = normalize(patient.full_name)
        original_digits = digits_only(patient.cedula)
        clinical = session.scalar(
            select(ClinicalRecordTable).where(ClinicalRecordTable.patient_id == "P0003")
        )
        assert clinical is not None
        original_allergy = normalize(clinical.allergies)
    assert original_name in before.patients["P0003"].textual
    assert original_digits in before.patients["P0003"].digits
    assert original_allergy in before.patients["P0003"].clinical
    assert digits_only("+593 99 000 0777") in before.p4_digits
    assert normalize("CANARY-INTERNAL-DOC-91bc") in before.p4_text

    service = PrivacyService(SqlPatientEraser(session_factory), HashChainedAuditLog(engine))
    await service.erase("P0003", now=NOW)
    after = await builder.build()
    assert original_name not in after.patients["P0003"].textual
    assert original_digits not in after.patients["P0003"].digits
    assert original_allergy not in after.patients["P0003"].clinical


def test_privacy_erase_cli(tmp_path: Path) -> None:
    home = tmp_path / "cli-home"
    runner = CliRunner()
    seeded = runner.invoke(cli_app, ["seed", "--home", str(home)])
    assert seeded.exit_code == 0, seeded.output
    erased = runner.invoke(cli_app, ["privacy", "erase", "P0003", "--yes", "--home", str(home)])
    assert erased.exit_code == 0, erased.output
    assert "Erased patient P0003" in erased.output

    engine = make_engine(home / "clinic.sqlite")
    try:
        status = HashChainedAuditLog(engine).verify_sync()
        assert status.ok is True
        assert status.count >= 2
        with sessionmaker(bind=engine)() as session:
            patient = session.get(PatientTable, "P0003")
            assert patient is not None
            assert patient.full_name == "[anonimizado]"
    finally:
        engine.dispose()

    missing = runner.invoke(cli_app, ["privacy", "erase", "P9999", "--yes", "--home", str(home)])
    assert missing.exit_code == 1


def test_privacy_erase_service_is_noop_for_unknown_patient(
    seeded: tuple[Engine, sessionmaker[Session]],
) -> None:
    engine, session_factory = seeded
    audit = HashChainedAuditLog(engine)
    service = PrivacyService(SqlPatientEraser(session_factory), audit)
    outcome = asyncio.run(service.erase("P9999", now=NOW))
    assert outcome.existed is False
    assert asyncio.run(audit.list(event="privacy.erased")) == []
