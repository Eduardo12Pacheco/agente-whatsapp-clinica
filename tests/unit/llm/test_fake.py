"""Scripted fake chat model (D5/S14): tool calls, cursors, interpolation."""

from __future__ import annotations

import asyncio
import json

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from clinic_whatsapp_agent.adapters.llm.fake import (
    FakeChatModelAdapter,
    FakeSummaryChatModel,
    ScriptedChatModel,
    ScriptRuntime,
)
from clinic_whatsapp_agent.adapters.llm.scripts import (
    MappingPersonaResolver,
    ScriptContext,
    ScriptError,
    ScriptExhausted,
    load_script_text,
)
from clinic_whatsapp_agent.application.ports import ModelUnavailable
from clinic_whatsapp_agent.locale.es_EC import MSG

SIMPLE_SCRIPT = """
script_id: demo_booking
entries:
  - say: "Hola {{persona.P0002.name}}, ¿en qué le ayudo?"
  - call:
      tool: find_available_slots
      args:
        service_code: LIM
        limit: 3
  - say: "Tengo estas opciones: ${last_tool.slots.0.label}"
  - call:
      tool: book_appointment
      args:
        slot_id: $tool.find_available_slots.slots.0.slot_id
  - say: "Listo, su cita quedó agendada."
"""


def _runtime(strict: bool = True) -> ScriptRuntime:
    context = ScriptContext(
        personas=MappingPersonaResolver({"P0002": {"name": "Carlos"}}),
    )
    script = load_script_text(SIMPLE_SCRIPT, context=context)
    return ScriptRuntime(
        scripts={script.script_id: script},
        default_script=script.script_id,
        strict=strict,
        context=context,
    )


def _first_tool_message(ai: AIMessage, payload: dict[str, object]) -> ToolMessage:
    assert ai.tool_calls
    return ToolMessage(
        content=json.dumps(payload),
        tool_call_id=str(ai.tool_calls[0]["id"]),
        name=str(ai.tool_calls[0]["name"]),
    )


def test_bind_tools_invoke_returns_tool_call_and_usage() -> None:
    model = ScriptedChatModel(_runtime())
    bound = model.bind_tools([{"name": "find_available_slots"}])
    first = bound.invoke([HumanMessage(content="Hola")], conversation_id="c1")
    assert isinstance(first, AIMessage)
    assert first.content == "Hola Carlos, ¿en qué le ayudo?"
    assert first.usage_metadata is not None
    assert first.usage_metadata["input_tokens"] >= 1
    assert first.usage_metadata["total_tokens"] >= 1

    second = bound.invoke([HumanMessage(content="Quiero una limpieza")], conversation_id="c1")
    assert second.tool_calls[0]["name"] == "find_available_slots"
    assert second.tool_calls[0]["args"] == {"service_code": "LIM", "limit": 3}
    assert second.usage_metadata is not None


def test_say_interpolates_last_tool_json_path() -> None:
    model = ScriptedChatModel(_runtime())
    first = model.invoke([HumanMessage(content="Hola")], conversation_id="c1")
    assert isinstance(first, AIMessage)
    tool_call = model.invoke([HumanMessage(content="¿horarios?")], conversation_id="c1")
    assert isinstance(tool_call, AIMessage)
    tool_message = _first_tool_message(
        tool_call, {"slots": [{"label": "mié 2 dic 10:00", "slot_id": "D01|URD|LIM|x"}]}
    )
    reply = model.invoke(
        [HumanMessage(content="ok"), tool_call, tool_message], conversation_id="c1"
    )
    assert isinstance(reply, AIMessage)
    assert reply.content == "Tengo estas opciones: mié 2 dic 10:00"


def test_args_resolve_tool_json_path_by_tool_name() -> None:
    model = ScriptedChatModel(_runtime())
    model.invoke([HumanMessage(content="Hola")], conversation_id="c1")
    slots_call = model.invoke([HumanMessage(content="slots")], conversation_id="c1")
    assert isinstance(slots_call, AIMessage)
    slots_message = _first_tool_message(
        slots_call,
        {"slots": [{"label": "mié 2 dic 10:00", "slot_id": "D01|URD|LIM|2026-12-02T10:00"}]},
    )
    listing = model.invoke(
        [HumanMessage(content="opciones"), slots_call, slots_message], conversation_id="c1"
    )
    assert isinstance(listing, AIMessage)
    assert listing.content == "Tengo estas opciones: mié 2 dic 10:00"
    book_call = model.invoke(
        [HumanMessage(content="agende"), slots_call, slots_message], conversation_id="c1"
    )
    assert isinstance(book_call, AIMessage)
    assert book_call.tool_calls[0]["args"] == {"slot_id": "D01|URD|LIM|2026-12-02T10:00"}


def test_missing_json_path_raises_script_error() -> None:
    text = """
script_id: missing
entries:
  - call:
      tool: x
      args:
        value: $last_tool.nope.0
"""
    runtime = ScriptRuntime(scripts={"missing": load_script_text(text)}, default_script="missing")
    model = ScriptedChatModel(runtime)
    tool_message = ToolMessage(content=json.dumps({"slots": []}), tool_call_id="call_x", name="x")
    with pytest.raises(ScriptError, match="nope"):
        model.invoke([HumanMessage(content="hi"), tool_message], conversation_id="c1")


def test_strict_mode_raises_after_the_last_entry() -> None:
    runtime = ScriptRuntime(
        scripts={"short": load_script_text("script_id: short\nentries:\n  - say: hola\n")},
        default_script="short",
        strict=True,
    )
    model = ScriptedChatModel(runtime)
    model.invoke([HumanMessage(content="hi")], conversation_id="c1")
    with pytest.raises(ScriptExhausted):
        model.invoke([HumanMessage(content="again")], conversation_id="c1")


def test_lenient_mode_answers_with_the_demo_sentence() -> None:
    runtime = ScriptRuntime(
        scripts={"short": load_script_text("script_id: short\nentries:\n  - say: hola\n")},
        default_script="short",
        strict=False,
    )
    model = ScriptedChatModel(runtime)
    model.invoke([HumanMessage(content="hi")], conversation_id="c1")
    reply = model.invoke([HumanMessage(content="again")], conversation_id="c1")
    assert isinstance(reply, AIMessage)
    assert reply.content == MSG.demo_mode


def test_per_conversation_cursors_are_independent() -> None:
    model = ScriptedChatModel(_runtime())
    c1_first = model.invoke([HumanMessage(content="a")], conversation_id="c1")
    c2_first = model.invoke([HumanMessage(content="b")], conversation_id="c2")
    assert isinstance(c1_first, AIMessage)
    assert isinstance(c2_first, AIMessage)
    assert c1_first.content == c2_first.content
    c1_second = model.invoke([HumanMessage(content="c")], conversation_id="c1")
    assert isinstance(c1_second, AIMessage)
    assert c1_second.tool_calls[0]["name"] == "find_available_slots"


def test_raise_entries_map_to_model_unavailable() -> None:
    runtime = ScriptRuntime(
        scripts={"boom": load_script_text("script_id: boom\nentries:\n  - raise: timeout\n")},
        default_script="boom",
    )
    model = ScriptedChatModel(runtime)
    with pytest.raises(ModelUnavailable) as excinfo:
        model.invoke([HumanMessage(content="hi")], conversation_id="c1")
    assert excinfo.value.provider == "fake"
    assert "timeout" in str(excinfo.value)


def test_multiple_calls_entry_returns_two_tool_calls() -> None:
    text = """
script_id: multi
entries:
  - calls:
      - tool: verify_identity
        args: {cedula: "2800000002", birth_date: "1992-07-25"}
      - tool: get_my_appointments
        args: {}
"""
    runtime = ScriptRuntime(scripts={"multi": load_script_text(text)}, default_script="multi")
    reply = ScriptedChatModel(runtime).invoke([HumanMessage(content="hi")], conversation_id="c1")
    assert isinstance(reply, AIMessage)
    assert [call["name"] for call in reply.tool_calls] == [
        "verify_identity",
        "get_my_appointments",
    ]


def test_runtime_can_switch_script_per_conversation() -> None:
    other = load_script_text("script_id: other\nentries:\n  - say: otra respuesta\n")
    runtime = ScriptRuntime(
        scripts={
            "short": load_script_text("script_id: short\nentries:\n  - say: hola\n"),
            "other": other,
        },
        default_script="short",
    )
    runtime.use_script("c9", "other")
    model = ScriptedChatModel(runtime)
    reply = model.invoke([HumanMessage(content="hi")], conversation_id="c9")
    assert isinstance(reply, AIMessage)
    assert reply.content == "otra respuesta"
    with pytest.raises(ScriptExhausted):
        model.invoke([HumanMessage(content="again")], conversation_id="c9")


def test_unknown_script_raises_script_error() -> None:
    runtime = ScriptRuntime(scripts={}, default_script="nope")
    with pytest.raises(ScriptError, match="nope"):
        ScriptedChatModel(runtime).invoke([HumanMessage(content="hi")], conversation_id="c1")


def test_fake_summary_model_does_not_consume_the_script() -> None:
    runtime = _runtime()
    summary = FakeSummaryChatModel()
    reply = summary.invoke([HumanMessage(content="resume")])
    assert isinstance(reply, AIMessage)
    assert reply.content == MSG.summary
    after = ScriptedChatModel(runtime).invoke([HumanMessage(content="hi")], conversation_id="c1")
    assert isinstance(after, AIMessage)
    assert after.content.startswith("Hola Carlos")


def test_fake_adapter_implements_the_port() -> None:
    runtime = _runtime()
    adapter = FakeChatModelAdapter(runtime)
    assert isinstance(adapter.chat_model("agent"), BaseChatModel)
    assert isinstance(adapter.chat_model("summary"), BaseChatModel)
    info = adapter.describe()
    assert info.provider == "fake"
    assert info.model == "demo_booking"
    health = asyncio.run(adapter.health())
    assert health.ok is True
    assert health.reachable is True
