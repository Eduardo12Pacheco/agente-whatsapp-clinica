"""Repository and unit-of-work behaviour over a migrated SQLite database."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from clinic_whatsapp_agent.adapters.persistence.repositories import (
    SqlAppointmentRepository,
    SqlApprovalRepository,
    SqlCatalogRepository,
    SqlConversationRepository,
    SqlEvalRunRepository,
    SqlIdentityAttemptRepository,
    SqlInboundEventRepository,
    SqlOutboxRepository,
    SqlPatientRepository,
    SqlReminderRepository,
    SqlSessionRepository,
    SqlTicketRepository,
    SqlTraceStore,
    SqlUserRepository,
)
from clinic_whatsapp_agent.adapters.persistence.tables import (
    BranchTable,
    PractitionerTable,
    ServiceTable,
)
from clinic_whatsapp_agent.adapters.persistence.uow import UnitOfWork
from clinic_whatsapp_agent.application.dto import (
    Approval,
    Conversation,
    EvalRun,
    IdentityAttemptRecord,
    Message,
    OutboxItem,
    Reminder,
    Ticket,
    TraceRecord,
    User,
    UserSession,
)
from clinic_whatsapp_agent.domain.models import (
    Appointment,
    AppointmentStatus,
    ConversationStatus,
    Patient,
)

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _seed_catalog(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        session.add_all(
            [
                BranchTable(
                    code="URD",
                    name="Urdesa",
                    address="Av. Ficticia 101",
                    phone="(04) 000-0100",
                    lat=-2.17,
                    lon=-79.905,
                    hours_json="{}",
                ),
                BranchTable(
                    code="SAM",
                    name="Samborondón",
                    address="Km 1.5 Vía Ficticia",
                    phone="(04) 000-0100",
                    lat=-2.132,
                    lon=-79.868,
                    hours_json="{}",
                ),
                PractitionerTable(
                    id="D01",
                    name="Dra. Valeria Mendoza",
                    specialty="Odontología general",
                    schedule_json='{"0": "URD"}',
                ),
                ServiceTable(
                    code="LIM",
                    name="Limpieza dental (profilaxis)",
                    duration_min=45,
                    price_usd=Decimal("40.00"),
                    practitioner_ids_json='["D01", "D05"]',
                    notes="",
                ),
            ]
        )
        session.commit()


def _patient() -> Patient:
    return Patient(
        id="P0001",
        full_name="María Ortiz",
        cedula="2801234567",
        birth_date=date(1990, 5, 12),
        sex="F",
        phone="+593990001001",
        email="maria@paciente.example",
        preferred_branch="URD",
        insurer="Seguros Andinos Demo",
        consent_lopdp_at=NOW,
    )


def _appointment() -> Appointment:
    return Appointment(
        id="appt_00000000000000000000001",
        patient_id="P0001",
        practitioner_id="D01",
        branch_code="URD",
        service_code="LIM",
        start_at=NOW + timedelta(days=1),
        duration_min=45,
        status=AppointmentStatus.SCHEDULED,
        created_via="simulator",
        created_conversation_id="conv_00000000000000000000001",
    )


def _conversation() -> Conversation:
    return Conversation(
        id="conv_00000000000000000000001",
        channel="simulator",
        external_chat_id="sim:593990001001",
        display_name="María",
        patient_id="P0001",
        status=ConversationStatus.BOT,
        verification={"status": "verified", "patient_id": "P0001"},
        risk_score=10,
        metadata={"scenario_id": "demo_booking"},
    )


async def test_catalog_repository_reads_typed_values(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_catalog(session_factory)
    repository = SqlCatalogRepository(session_factory)

    branches = await repository.branches()
    practitioners = await repository.practitioners()
    services = await repository.services()

    assert [branch.code for branch in branches] == ["SAM", "URD"]
    assert practitioners[0].schedule == {0: "URD"}
    assert services[0].price_usd == Decimal("40.00")
    assert services[0].practitioners == ("D01", "D05")


async def test_patient_repository_round_trip_and_anonymise(
    session_factory: sessionmaker[Session],
) -> None:
    repository = SqlPatientRepository(session_factory)
    patient = _patient()

    await repository.add(patient, now=NOW)

    assert await repository.get("P0001") == patient
    assert await repository.find_by_cedula("2801234567") == patient
    assert await repository.find_by_phone("+593990001001") == patient
    assert [row.id for row in await repository.search("Ortiz")] == ["P0001"]

    updated = replace(patient, insurer="Salud Pacífico Demo")
    await repository.update(updated)
    assert (await repository.get("P0001")).insurer == "Salud Pacífico Demo"  # type: ignore[union-attr]

    assert await repository.anonymise("P0001", now=NOW + timedelta(days=1)) is True
    erased = await repository.get("P0001")
    assert erased is not None
    assert erased.full_name == "[anonimizado]"
    assert erased.phone == ""
    assert erased.cedula.startswith("ERASED-")


async def test_appointment_repository_queries_and_mutations(
    session_factory: sessionmaker[Session],
) -> None:
    repository = SqlPatientRepository(session_factory)
    await repository.add(_patient(), now=NOW)
    appointments = SqlAppointmentRepository(session_factory)
    appointment = _appointment()
    await appointments.add(appointment, now=NOW)

    loaded = await appointments.get(appointment.id)
    assert loaded is not None
    assert loaded.duration_min == 45
    assert loaded.created_via == "simulator"
    assert [row.id for row in await appointments.list_for_patient("P0001", now=NOW)] == [
        appointment.id
    ]
    assert await appointments.list_for_patient("P0001", now=NOW + timedelta(days=2)) == []
    assert len(await appointments.overlapping("D01", NOW - timedelta(days=1), NOW)) == 0
    assert (
        len(
            await appointments.overlapping(
                "D01", appointment.start_at, appointment.start_at + timedelta(minutes=30)
            )
        )
        == 1
    )
    assert await appointments.upcoming_count("P0001", now=NOW) == 1
    assert await appointments.has_service_history("P0001", ["LIM"]) is True

    confirmed = await appointments.confirm(appointment.id, at=NOW)
    assert confirmed is not None
    assert confirmed.confirmed_at == NOW

    moved = await appointments.move(
        appointment.id,
        start_at=appointment.start_at + timedelta(days=1),
        duration_min=45,
        now=NOW,
    )
    assert moved is not None
    assert moved.start_at == appointment.start_at + timedelta(days=1)

    await appointments.add_change(
        appointment.id,
        kind="reschedule",
        at=NOW,
        by_conversation_id="conv_1",
        from_start_at=appointment.start_at,
        to_start_at=moved.start_at,
    )
    assert (
        await appointments.count_changes_since(
            appointment.id, kind="reschedule", since=NOW - timedelta(hours=1)
        )
        == 1
    )

    cancelled = await appointments.set_status(appointment.id, AppointmentStatus.CANCELLED, now=NOW)
    assert cancelled is not None
    assert cancelled.status is AppointmentStatus.CANCELLED


async def test_conversation_message_and_inbound_dedupe(
    session_factory: sessionmaker[Session],
) -> None:
    conversations = SqlConversationRepository(session_factory)
    conversation = _conversation()
    await conversations.create(conversation, now=NOW)

    loaded = await conversations.get(conversation.id)
    assert loaded is not None
    assert loaded.status is ConversationStatus.BOT
    assert loaded.verification["status"] == "verified"
    assert await conversations.get_by_chat("simulator", "sim:593990001001") is not None

    saved = await conversations.save(replace(conversation, unread_count=3), now=NOW)
    assert saved.unread_count == 3
    assert [row.id for row in await conversations.list(status="bot")] == [conversation.id]

    message = Message(
        id="msg_00000000000000000000001",
        conversation_id=conversation.id,
        direction="in",
        sender="patient",
        kind="text",
        body="Hola",
        external_id="ext-1",
        created_at=NOW,
    )
    await conversations.add_message(message)
    messages = await conversations.list_messages(conversation.id)
    assert [row.body for row in messages] == ["Hola"]

    await conversations.mark_read(conversation.id)
    assert (await conversations.get(conversation.id)).unread_count == 0  # type: ignore[union-attr]

    inbound = SqlInboundEventRepository(session_factory)
    assert await inbound.register("simulator", "ext-1", conversation_id=conversation.id) is True
    assert await inbound.register("simulator", "ext-1", conversation_id=conversation.id) is False


async def test_outbox_approval_ticket_and_reminder_repositories(
    session_factory: sessionmaker[Session],
) -> None:
    await SqlPatientRepository(session_factory).add(_patient(), now=NOW)
    appointments = SqlAppointmentRepository(session_factory)
    appointment = _appointment()
    await appointments.add(appointment, now=NOW)

    outbox = SqlOutboxRepository(session_factory)
    item = OutboxItem(
        id="out_00000000000000000000001",
        conversation_id="conv_1",
        channel="simulator",
        external_chat_id="sim:593990001001",
        payload={"text": "Hola"},
        idempotency_key="key-1",
        next_attempt_at=NOW,
    )
    await outbox.enqueue(item)
    assert [row.id for row in await outbox.claim_due(NOW)] == [item.id]
    await outbox.mark_retry(item.id, next_attempt_at=NOW + timedelta(seconds=1), error="409")
    assert await outbox.claim_due(NOW) == []
    await outbox.mark_sent(item.id, now=NOW)
    await outbox.mark_dead(item.id, error="boom")

    approvals = SqlApprovalRepository(session_factory)
    approval = Approval(
        id="apr_1",
        conversation_id="conv_1",
        tool_call_id="call-1",
        tool="cancel_appointment",
        args={"appointment_id": appointment.id},
        risk="high",
        rule="cancel_lt_24h",
        description="Cancelar cita",
        patient_id="P0001",
        requested_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    first, created = await approvals.create_idempotent(approval)
    second, created_again = await approvals.create_idempotent(approval)
    assert created is True
    assert created_again is False
    assert second.id == first.id
    assert [row.id for row in await approvals.list(status="pending")] == ["apr_1"]
    decided = await approvals.decide(
        "apr_1", status="approved", reason=None, decided_by="u1", at=NOW
    )
    assert decided is not None
    assert decided.status == "approved"

    expiring = replace(approval, id="apr_2", tool_call_id="call-2")
    await approvals.create_idempotent(expiring)
    expired = await approvals.expire_due(NOW + timedelta(minutes=16))
    assert [row.id for row in expired] == ["apr_2"]

    tickets = SqlTicketRepository(session_factory)
    ticket = Ticket(
        id="tkt_1",
        conversation_id="conv_1",
        reason="lockout",
        priority="normal",
        summary="Resumen",
        created_at=NOW,
    )
    await tickets.create(ticket)
    assert (await tickets.get("tkt_1")).reason == "lockout"  # type: ignore[union-attr]
    await tickets.take("tkt_1", user_id="u1", at=NOW)
    await tickets.close("tkt_1", at=NOW + timedelta(minutes=1))

    reminders = SqlReminderRepository(session_factory)
    reminder = Reminder(
        id="rem_1",
        appointment_id=appointment.id,
        kind="t_minus_24h",
        due_at=NOW,
        conversation_id="conv_1",
    )
    await reminders.create(reminder)
    assert [row.id for row in await reminders.due(NOW)] == ["rem_1"]
    await reminders.mark_sent("rem_1", at=NOW)
    await reminders.mark_replied("rem_1", at=NOW, action="confirm")
    await reminders.cancel_for_appointment(appointment.id, kind="t_minus_24h")


async def test_identity_user_session_trace_and_eval_repositories(
    session_factory: sessionmaker[Session],
) -> None:
    attempts = SqlIdentityAttemptRepository(session_factory)
    for index in range(3):
        await attempts.add(
            IdentityAttemptRecord(
                id=f"att_{index}",
                cedula_hash="a" * 64,
                conversation_id="conv_1",
                at=NOW,
                success=False,
            )
        )
    assert await attempts.count_failures("a" * 64, since=NOW - timedelta(hours=1)) == 3
    assert len(await attempts.list_for_conversation("conv_1")) == 3

    users = SqlUserRepository(session_factory)
    user = User(
        id="usr_1",
        username="recepcion",
        password_hash="hash",  # noqa: S106 - fake hash, never used to authenticate
        role="recepcion",
        created_at=NOW,
    )
    await users.create(user)
    assert (await users.find_by_username("recepcion")).id == "usr_1"  # type: ignore[union-attr]
    assert [row.username for row in await users.list()] == ["recepcion"]
    await users.update(replace(user, disabled=True))
    assert (await users.get("usr_1")).disabled is True  # type: ignore[union-attr]

    sessions = SqlSessionRepository(session_factory)
    session = UserSession(
        token_hash="b" * 64,
        user_id="usr_1",
        csrf_token="csrf",  # noqa: S106 - fake token in a test fixture
        created_at=NOW,
        last_seen_at=NOW,
        expires_at=NOW + timedelta(hours=8),
    )
    await sessions.create(session)
    loaded_session = await sessions.get("b" * 64)
    assert loaded_session is not None
    assert loaded_session.csrf_token == "csrf"  # noqa: S105 - fake test value
    await sessions.delete_for_user("usr_1")
    assert await sessions.get("b" * 64) is None

    traces = SqlTraceStore(session_factory)
    trace = TraceRecord(
        id="trc_1",
        conversation_id="conv_1",
        run_id="run-1",
        started_at=NOW,
        duration_ms=120,
        status="ok",
        model="fake",
        input_tokens=10,
        output_tokens=5,
        steps=[{"node": "agent", "duration_ms": 100}],
        policy={"decisions": 1},
    )
    await traces.save(trace)
    assert (await traces.get("run-1")).steps == trace.steps  # type: ignore[union-attr]
    assert [row.run_id for row in await traces.list(conversation_id="conv_1")] == ["run-1"]

    eval_runs = SqlEvalRunRepository(session_factory)
    run = EvalRun(
        id="evr_1",
        started_at=NOW,
        mode="fake",
        model="fake",
        summary={"scenario_count": 60},
        report_path="report.json",
    )
    await eval_runs.save(run)
    assert (await eval_runs.get("evr_1")).summary["scenario_count"] == 60  # type: ignore[union-attr]
    assert [row.id for row in await eval_runs.list()] == ["evr_1"]


async def test_unit_of_work_commits_and_rolls_back(
    session_factory: sessionmaker[Session],
) -> None:
    with UnitOfWork(session_factory) as uow:
        await uow.patients.add(_patient(), now=NOW)
    assert await SqlPatientRepository(session_factory).get("P0001") is not None

    async def _write_then_fail(unit: UnitOfWork) -> None:
        await unit.patients.add(replace(_patient(), id="P0002"), now=NOW)
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError), UnitOfWork(session_factory) as uow:
        await _write_then_fail(uow)
    assert await SqlPatientRepository(session_factory).get("P0002") is None
