"""Runtime dependencies handed to graph nodes through the LangGraph context.

The graph itself is pure orchestration: every I/O happens through these ports
and services, so application code never imports an adapter module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from clinic_whatsapp_agent.application.facts import ClinicFacts
from clinic_whatsapp_agent.application.ports import (
    AppointmentRepository,
    ApprovalRepository,
    AuditLogPort,
    ChatModelPort,
    Clock,
    ConversationRepository,
    IdentityAttemptRepository,
    PatientRepository,
    ReminderRepository,
    TicketRepository,
    TraceStore,
)
from clinic_whatsapp_agent.application.services.appointments_service import (
    AppointmentsService,
)
from clinic_whatsapp_agent.application.services.handoff_service import HandoffService
from clinic_whatsapp_agent.application.services.knowledge_service import KnowledgeService
from clinic_whatsapp_agent.application.services.patients_service import PatientsService
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.policy.output_filter import OutputFilter

if TYPE_CHECKING:
    from clinic_whatsapp_agent.application.graph.gate import ToolExecutor

__all__ = ["GraphDeps"]


def _new_executor() -> ToolExecutor:
    from clinic_whatsapp_agent.application.graph.gate import ToolExecutor  # noqa: PLC0415

    return ToolExecutor()


@dataclass(frozen=True, slots=True)
class GraphDeps:
    """Ports, services and configuration used by one compiled graph."""

    settings: Settings
    clock: Clock
    facts: ClinicFacts
    chat_model: ChatModelPort
    knowledge: KnowledgeService
    patients: PatientRepository
    appointments: AppointmentRepository
    reminders: ReminderRepository
    conversations: ConversationRepository
    approvals: ApprovalRepository
    tickets: TicketRepository
    identity_attempts: IdentityAttemptRepository
    audit: AuditLogPort
    traces: TraceStore
    patients_service: PatientsService
    appointments_service: AppointmentsService
    handoff_service: HandoffService
    output_filter: OutputFilter | None = None
    executor: ToolExecutor = field(default_factory=_new_executor)
