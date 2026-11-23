"""YAML script loading, placeholders and JSON-path interpolation (D5)."""

from __future__ import annotations

import pytest
import yaml

from clinic_whatsapp_agent.adapters.llm.scripts import (
    MappingAppointmentResolver,
    MappingPersonaResolver,
    ScriptContext,
    ScriptError,
    ScriptExhausted,
    load_script_file,
    load_script_text,
    load_scripts_dir,
)


def _script_text() -> str:
    return """
script_id: demo_booking
entries:
  - say: "Hola {{persona.P0002.name}}"
  - call:
      tool: find_available_slots
      args:
        service_code: LIM
        limit: 3
    say: "Opciones: ${last_tool.slots.0.label}"
  - calls:
      - tool: verify_identity
        args:
          cedula: "{{persona.P0002.cedula}}"
          birth_date: "{{persona.P0002.birth_date}}"
      - tool: get_my_appointments
        args: {}
"""


def _context() -> ScriptContext:
    return ScriptContext(
        personas=MappingPersonaResolver(
            {
                "P0002": {
                    "name": "Carlos",
                    "cedula": "2800000002",
                    "birth_date": "1992-07-25",
                }
            }
        ),
        appointments=MappingAppointmentResolver(
            {"P0002": {"id": "appt_1", "start_human": "15 dic 09:00"}}
        ),
    )


def test_load_script_resolves_persona_placeholders_at_load_time() -> None:
    script = load_script_text(_script_text(), context=_context())
    assert script.entries[0].say == "Hola Carlos"
    second = script.entries[2].calls[0]
    assert second.args["cedula"] == "2800000002"
    assert second.args["birth_date"] == "1992-07-25"


def test_load_script_resolves_appointment_placeholders() -> None:
    text = """
script_id: appt
entries:
  - say: "Su cita es el {{appt.P0002.next.start_human}}"
"""
    script = load_script_text(text, context=_context())
    assert script.entries[0].say == "Su cita es el 15 dic 09:00"


def test_unknown_placeholder_raises_script_error() -> None:
    text = """
script_id: broken
entries:
  - say: "Hola {{persona.P9999.name}}"
"""
    with pytest.raises(ScriptError, match="P9999"):
        load_script_text(text, context=_context())


def test_missing_context_raises_script_error() -> None:
    with pytest.raises(ScriptError, match="persona"):
        load_script_text("script_id: x\nentries:\n  - say: '{{persona.P0001.name}}'\n")


def test_validation_error_names_script_and_entry_index() -> None:
    text = """
script_id: broken
entries:
  - call: {}
"""
    with pytest.raises(ScriptError, match="entry 0"):
        load_script_text(text)


def test_invalid_entry_shape_is_rejected() -> None:
    with pytest.raises(ScriptError, match="entry 0"):
        load_script_text("script_id: x\nentries:\n  - call: {tool: t}\n    calls: [{tool: u}]\n")


def test_empty_entries_is_rejected() -> None:
    with pytest.raises(ScriptError, match="at least one entry"):
        load_script_text("script_id: x\nentries: []\n")


def test_raise_must_use_a_known_mode() -> None:
    with pytest.raises(ScriptError, match="entry 0"):
        load_script_text("script_id: x\nentries:\n  - raise: explosion\n")


def test_load_script_file_and_directory(tmp_path) -> None:
    path = tmp_path / "demo.yaml"
    path.write_text(_script_text(), encoding="utf-8")
    script = load_script_file(path, context=_context())
    assert script.script_id == "demo_booking"
    scripts = load_scripts_dir(tmp_path, context=_context())
    assert set(scripts) == {"demo_booking"}


def test_load_script_file_requires_mapping(tmp_path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(ScriptError, match="mapping"):
        load_script_file(path)


def test_load_script_rejects_unknown_top_level_key() -> None:
    with pytest.raises(ScriptError):
        load_script_text("script_id: x\nentries:\n  - say: hola\nrogue: true\n")


def test_script_context_reports_bad_appointment_path() -> None:
    text = "script_id: x\nentries:\n  - say: '{{appt.P0002.next.nope}}'\n"
    with pytest.raises(ScriptError, match="nope"):
        load_script_text(text, context=_context())


def test_yaml_loader_keeps_args_nested() -> None:
    script = load_script_text(_script_text(), context=_context())
    assert script.entries[1].call is not None
    assert script.entries[1].call.args == {"service_code": "LIM", "limit": 3}
    assert script.entries[1].say == "Opciones: ${last_tool.slots.0.label}"


def test_script_exhausted_is_a_script_error() -> None:
    assert issubclass(ScriptExhausted, ScriptError)
    parsed = yaml.safe_load("script_id: x\nentries:\n  - say: hola\n")
    assert parsed["script_id"] == "x"
