"""Unit of work: group several repository calls in one SQLite transaction."""

from __future__ import annotations

from types import TracebackType

from sqlalchemy.orm import Session

from clinic_whatsapp_agent.adapters.persistence.repositories import (
    SessionFactory,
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

__all__ = ["UnitOfWork"]


class UnitOfWork:
    """Context manager that commits on success and rolls back on failure.

    ``with UnitOfWork(session_factory) as uow: uow.patients.add(...)`` — every
    repository attribute shares the same session and transaction.
    """

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._committed = False
        self.catalog: SqlCatalogRepository
        self.patients: SqlPatientRepository
        self.appointments: SqlAppointmentRepository
        self.conversations: SqlConversationRepository
        self.inbound_events: SqlInboundEventRepository
        self.outbox: SqlOutboxRepository
        self.approvals: SqlApprovalRepository
        self.tickets: SqlTicketRepository
        self.reminders: SqlReminderRepository
        self.identity_attempts: SqlIdentityAttemptRepository
        self.users: SqlUserRepository
        self.sessions: SqlSessionRepository
        self.traces: SqlTraceStore
        self.eval_runs: SqlEvalRunRepository

    @property
    def session(self) -> Session:
        """Return the transaction-bound session (raises outside the context)."""
        if self._session is None:
            raise RuntimeError("UnitOfWork is not active")
        return self._session

    def __enter__(self) -> UnitOfWork:
        session = self._session_factory()
        self._session = session
        self._transaction = session.begin()
        bound = {"session": session}
        self.catalog = SqlCatalogRepository(self._session_factory, **bound)
        self.patients = SqlPatientRepository(self._session_factory, **bound)
        self.appointments = SqlAppointmentRepository(self._session_factory, **bound)
        self.conversations = SqlConversationRepository(self._session_factory, **bound)
        self.inbound_events = SqlInboundEventRepository(self._session_factory, **bound)
        self.outbox = SqlOutboxRepository(self._session_factory, **bound)
        self.approvals = SqlApprovalRepository(self._session_factory, **bound)
        self.tickets = SqlTicketRepository(self._session_factory, **bound)
        self.reminders = SqlReminderRepository(self._session_factory, **bound)
        self.identity_attempts = SqlIdentityAttemptRepository(self._session_factory, **bound)
        self.users = SqlUserRepository(self._session_factory, **bound)
        self.sessions = SqlSessionRepository(self._session_factory, **bound)
        self.traces = SqlTraceStore(self._session_factory, **bound)
        self.eval_runs = SqlEvalRunRepository(self._session_factory, **bound)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        del exc_type, tb
        session = self.session
        try:
            if exc is None:
                self._transaction.commit()
                self._committed = True
            else:
                self._transaction.rollback()
        finally:
            session.close()
            self._session = None
