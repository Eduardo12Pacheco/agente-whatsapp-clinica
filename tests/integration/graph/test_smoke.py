"""Smoke test: the compiled graph answers through the full fake stack."""

from __future__ import annotations

from pathlib import Path

from tests.support.graph_harness import GraphHarness


async def test_first_contact_answer_contains_privacy_notice(tmp_path: Path) -> None:
    harness = await GraphHarness.create(
        tmp_path,
        scripts={
            "default": """
script_id: default
entries:
  - call: {tool: get_price, args: {service_code: LIM}}
  - say: "La limpieza dental cuesta ${last_tool.price_usd}."
"""
        },
    )
    try:
        output = await harness.send("¿Cuánto cuesta una limpieza?")
        reply = GraphHarness.reply(output)
        assert "40.00" in reply
        assert "Ley Orgánica de Protección de Datos Personales" in reply
    finally:
        await harness.close()
