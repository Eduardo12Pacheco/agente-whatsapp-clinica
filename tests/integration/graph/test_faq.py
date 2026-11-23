"""FAQ path: tool calls, prices and the first-contact notice (S1/S2)."""

from __future__ import annotations

from pathlib import Path

from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.graph_harness import GraphHarness

_PRICE_SCRIPT = """
script_id: default
entries:
  - call: {tool: get_price, args: {service_code: LIM}}
  - say: "La limpieza dental cuesta ${last_tool.price_usd} y dura ${last_tool.duration_min} minutos."
  - call: {tool: get_price, args: {service_code: LIM}}
  - say: "La limpieza dura 45 minutos."
"""


async def test_price_answer_uses_tool_data_and_notice_is_sent_once(tmp_path: Path) -> None:
    harness = await GraphHarness.create(tmp_path, scripts={"default": _PRICE_SCRIPT})
    try:
        first = await harness.send("¿Cuánto cuesta una limpieza?")
        first_reply = GraphHarness.reply(first)
        assert "40.00" in first_reply
        assert "45" in first_reply
        assert MSG.privacy in first_reply
        assert "asistente de inteligencia artificial" in first_reply

        second = await harness.send("¿Y cuánto dura?")
        second_reply = GraphHarness.reply(second)
        assert MSG.privacy not in second_reply
        assert harness.deps.executor.executed == 2
        assert harness.deps.executor.violations == 0
        assert "policy.tool_allowed" in await harness.audit_events()
    finally:
        await harness.close()


async def test_slots_are_searchable_without_verification(tmp_path: Path) -> None:
    script = """
script_id: default
entries:
  - call: {tool: find_available_slots, args: {service_code: LIM, limit: 3}}
  - say: "Hay ${last_tool.count} horarios disponibles."
"""
    harness = await GraphHarness.create(tmp_path, scripts={"default": script})
    try:
        output = await harness.send("¿Qué horarios tienen para una limpieza?")
        state = await harness.state()
        tool_messages = [m for m in state["messages"] if type(m).__name__ == "ToolMessage"]
        assert tool_messages
        assert "slots" in str(tool_messages[0].content)
        assert "Hay 3 horarios disponibles." in GraphHarness.reply(output)
        assert harness.deps.executor.executed == 1
    finally:
        await harness.close()


async def test_clinic_info_returns_exact_hours(tmp_path: Path) -> None:
    script = """
script_id: default
entries:
  - call: {tool: get_clinic_info, args: {topic: hours}}
  - say: "El sábado atendemos de 08:00 a 13:00."
"""
    harness = await GraphHarness.create(tmp_path, scripts={"default": script})
    try:
        output = await harness.send("¿A qué hora abren los sábados?")
        assert "08:00" in str((await harness.state()).get("messages"))
        assert "sábado" in GraphHarness.reply(output)
    finally:
        await harness.close()
