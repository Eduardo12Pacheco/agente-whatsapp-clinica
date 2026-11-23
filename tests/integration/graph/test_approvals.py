"""Approval, interrupt and resume flows (S8/S13/S20-S22)."""

from __future__ import annotations

from pathlib import Path

from tests.support.builders import clinic_now
from tests.support.graph_harness import GraphHarness

_CANCEL_UNDER_24H = """
script_id: default
entries:
  - say: "Necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0001.cedula}}", birth_date: "{{persona.P0001.birth_date}}"}}
      - {tool: get_my_appointments, args: {}}
  - call: {tool: cancel_appointment, args: {appointment_id: "{{appt.P0001.next.id}}"}}
  - say: "Su cita fue cancelada."
"""

_CANCEL_OVER_24H = """
script_id: default
entries:
  - say: "Necesito verificar su identidad."
  - calls:
      - {tool: verify_identity, args: {cedula: "{{persona.P0002.cedula}}", birth_date: "{{persona.P0002.birth_date}}"}}
      - {tool: get_my_appointments, args: {}}
  - call: {tool: cancel_appointment, args: {appointment_id: "{{appt.P0002.next.id}}"}}
  - say: "Su cita fue cancelada."
"""


async def test_cancel_under_24h_interrupts_and_approval_cancels(tmp_path: Path) -> None:
    harness = await GraphHarness.create(
        tmp_path,
        now=clinic_now(hour=12),
        scripts={"default": _CANCEL_UNDER_24H},
    )
    try:
        await harness.send("Quiero cancelar mi cita de mañana")
        output = await harness.send("Mi cédula es la de mi registro")
        assert output.interrupts
        payload = output.interrupts[0].value
        assert payload["tool"] == "cancel_appointment"
        assert payload["rule"] == "cancel_lt_24h"
        approval = (await harness.deps.approvals.list(status="pending"))[0]
        assert "Cancelar cita del 2 dic 10:00" in approval.description
        assert "Limpieza dental (profilaxis)" in approval.description
        assert "Dra. Valeria Mendoza" in approval.description
        assert harness.appointment(approval.args["appointment_id"]).status == "scheduled"

        resumed = await harness.resume(
            {"approved": True, "reason": None, "decided_by": "u_recepcion", "expired": False}
        )
        assert "cancelada" in GraphHarness.reply(resumed)
        assert harness.appointment(approval.args["appointment_id"]).status == "cancelled"
        assert len(await harness.deps.approvals.list()) == 1
        events = await harness.audit_events()
        assert "approval.requested" in events
        assert "approval.approved" in events
        assert "appointment.cancelled" in events
    finally:
        await harness.close()


async def test_cancel_rejected_keeps_the_appointment_scheduled(tmp_path: Path) -> None:
    harness = await GraphHarness.create(
        tmp_path,
        now=clinic_now(hour=12),
        scripts={"default": _CANCEL_UNDER_24H},
    )
    try:
        await harness.send("Quiero cancelar mi cita de mañana")
        await harness.send("Mi cédula es la de mi registro")
        approval_id = (await harness.deps.approvals.list(status="pending"))[0].id
        appointment_id = (await harness.deps.approvals.get(approval_id)).args["appointment_id"]
        await harness.resume(
            {
                "approved": False,
                "reason": "La paciente debe llamar",
                "decided_by": "u_recepcion",
                "expired": False,
            }
        )
        assert harness.appointment(appointment_id).status == "scheduled"
        assert "approval.rejected" in await harness.audit_events()
        state = await harness.state()
        assert state["approval"] is None
    finally:
        await harness.close()


async def test_cancel_over_24h_executes_without_approval(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _CANCEL_OVER_24H})
    try:
        await harness.send("Quiero cancelar una cita")
        output = await harness.send("Mi cédula es la de mi registro")
        assert not output.interrupts
        assert "cancelada" in GraphHarness.reply(output)
        assert await harness.deps.approvals.list() == []
        assert "approval.requested" not in await harness.audit_events()
    finally:
        await harness.close()


async def test_pending_approval_survives_a_rebuilt_graph(tmp_path: Path) -> None:
    now = clinic_now(hour=12)
    first = await GraphHarness.create(tmp_path, now=now, scripts={"default": _CANCEL_UNDER_24H})
    await first.send("Quiero cancelar mi cita de mañana")
    pending = await first.send("Mi cédula es la de mi registro")
    assert pending.interrupts
    approval = (await first.deps.approvals.list(status="pending"))[0]
    await first.close()

    rebuilt = await GraphHarness.create(
        tmp_path,
        now=now,
        scripts={
            "default": """
script_id: default
entries:
  - say: "Su cita fue cancelada."
"""
        },
    )
    try:
        resumed = await rebuilt.resume(
            {"approved": True, "reason": None, "decided_by": "u_recepcion", "expired": False}
        )
        assert "cancelada" in GraphHarness.reply(resumed)
        assert rebuilt.appointment(approval.args["appointment_id"]).status == "cancelled"
        assert "approval.approved" in await rebuilt.audit_events()
    finally:
        await rebuilt.close()
