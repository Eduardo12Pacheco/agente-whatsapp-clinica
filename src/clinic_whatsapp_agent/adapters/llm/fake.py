"""Deterministic scripted chat model used by tests and CI (D5).

The model never performs I/O and returns exactly the scripted entries, including
tool calls, so policy controls can be exercised adversarially and deterministically.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    ToolCall,
    ToolMessage,
    UsageMetadata,
)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from pydantic import PrivateAttr

from clinic_whatsapp_agent.adapters.llm.scripts import (
    Script,
    ScriptContext,
    ScriptError,
    ScriptExhausted,
    ScriptNotFound,
    ToolCallSpec,
)
from clinic_whatsapp_agent.application.ports import ModelHealth, ModelInfo, ModelUnavailable
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = [
    "FakeChatModelAdapter",
    "FakeSummaryChatModel",
    "ScriptRuntime",
    "ScriptedChatModel",
]

_SAY_REFERENCE_RE = re.compile(
    r"\$\{(?P<source>last_tool|tool\.[A-Za-z_][A-Za-z0-9_]*)\.(?P<path>[^}]+)\}"
)


def _tool_name(tool: object) -> str:
    if isinstance(tool, Mapping):
        name = tool.get("name")
        if isinstance(name, str):
            return name
        function = tool.get("function")
        if isinstance(function, Mapping):
            function_name = function.get("name")
            if isinstance(function_name, str):
                return function_name
    for attribute in ("name", "__name__"):
        value = getattr(tool, attribute, None)
        if isinstance(value, str):
            return value
    schema = getattr(tool, "model_json_schema", None)
    if callable(schema):
        try:
            title = schema().get("title")
        except Exception:  # pragma: no cover - defensive
            title = None
        if isinstance(title, str):
            return title
    return type(tool).__name__


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, default=str)


def _estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def _tool_payload(message: BaseMessage) -> object:
    if not isinstance(message, ToolMessage):
        return None
    content = message.content
    if isinstance(content, str):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return content
    return content


def _find_tool_payload(messages: Sequence[BaseMessage], tool_name: str | None) -> object:
    for message in reversed(messages):
        if not isinstance(message, ToolMessage):
            continue
        if tool_name is not None and message.name != tool_name:
            continue
        return _tool_payload(message)
    label = tool_name or "last_tool"
    raise ScriptError(f"no ToolMessage available for {label!r}")


def _lookup_path(data: object, path: str) -> object:
    current = data
    for segment in path.split("."):
        if isinstance(current, Mapping):
            if segment not in current:
                raise ScriptError(f"missing path segment {segment!r} in {path!r}")
            current = current[segment]
            continue
        if isinstance(current, list):
            try:
                index = int(segment)
            except ValueError as exc:
                raise ScriptError(f"{segment!r} is not a list index") from exc
            if index < 0 or index >= len(current):
                raise ScriptError(f"list index {index} out of range for {path!r}")
            current = current[index]
            continue
        raise ScriptError(f"cannot descend into {type(current).__name__} at {path!r}")
    return current


def _resolve_reference(source: str, path: str, messages: Sequence[BaseMessage]) -> object:
    if source == "last_tool":
        payload = _find_tool_payload(messages, None)
    elif source.startswith("tool."):
        payload = _find_tool_payload(messages, source.removeprefix("tool."))
    else:  # pragma: no cover - regex restricts the source
        raise ScriptError(f"unknown tool reference source {source!r}")
    return _lookup_path(payload, path)


def _resolve_value(value: object, messages: Sequence[BaseMessage], *, label: str) -> object:
    if isinstance(value, str):
        if value.startswith("$last_tool.") or value.startswith("$tool."):
            source, _, path = value.removeprefix("$").partition(".")
            if source == "tool":
                tool_name, _, tool_path = path.partition(".")
                resolved = _resolve_reference(f"tool.{tool_name}", tool_path, messages)
            else:
                resolved = _resolve_reference(source, path, messages)
            return resolved
        return value
    if isinstance(value, list):
        return [_resolve_value(item, messages, label=label) for item in value]
    if isinstance(value, Mapping):
        return {
            str(key): _resolve_value(item, messages, label=label) for key, item in value.items()
        }
    return value


def _interpolate_say(text: str, messages: Sequence[BaseMessage], *, label: str) -> str:
    def replace(match: re.Match[str]) -> str:
        value = _resolve_reference(match.group("source"), match.group("path"), messages)
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False, sort_keys=True)

    return _SAY_REFERENCE_RE.sub(replace, text)


class ScriptRuntime:
    """Per-conversation cursors over one or more loaded scripts."""

    def __init__(  # noqa: PLR0913 - explicit runtime configuration
        self,
        scripts: Mapping[str, Script],
        *,
        default_script: str | None = None,
        conversation_scripts: Mapping[str, str] | None = None,
        strict: bool = True,
        context: ScriptContext | None = None,
        demo_message: str = MSG.demo_mode,
        call_id_factory: Callable[[int], str] | None = None,
    ) -> None:
        self._scripts = dict(scripts)
        self._default_script = default_script
        self._conversation_scripts = dict(conversation_scripts or {})
        self._strict = strict
        self._context = context or ScriptContext()
        self._demo_message = demo_message
        self._cursors: dict[str, int] = {}
        self._call_counter = 0
        self._call_id_factory = call_id_factory or (lambda number: f"call_{number}")

    @property
    def default_script(self) -> str | None:
        """Script used when a conversation has no explicit selection."""
        return self._default_script

    @property
    def strict(self) -> bool:
        """Whether exhausted scripts raise instead of returning the demo message."""
        return self._strict

    def use_script(self, conversation_id: str, script_id: str) -> None:
        """Select a script for one conversation, resetting only on a change.

        The simulator/eval pipeline re-declares the conversation's scenario on
        every inbound turn; re-selecting the *same* script must not rewind its
        cursor or a multi-turn scripted demo would repeat its first entry.
        """
        if script_id not in self._scripts:
            raise ScriptNotFound(f"script {script_id!r} is not loaded")
        if self._conversation_scripts.get(conversation_id) == script_id:
            return
        self._conversation_scripts[conversation_id] = script_id
        self._cursors[conversation_id] = 0

    def script_for(self, conversation_id: str | None) -> Script:
        """Return the script selected for a conversation."""
        key = conversation_id or "__default__"
        script_id = self._conversation_scripts.get(key, self._default_script)
        if script_id is None:
            raise ScriptNotFound(f"no script configured for conversation {key!r}")
        script = self._scripts.get(script_id)
        if script is None:
            raise ScriptNotFound(f"script {script_id!r} is not loaded")
        return script

    def next_message(
        self,
        messages: Sequence[BaseMessage],
        *,
        conversation_id: str | None,
        bound_tools: Sequence[str] = (),
    ) -> AIMessage:
        """Return the next scripted message for a conversation."""
        del bound_tools  # scripts are authoritative; the argument is bound for parity
        key = conversation_id or "__default__"
        script = self.script_for(conversation_id)
        cursor = self._cursors.get(key, 0)
        if cursor >= len(script.entries):
            if self._strict:
                raise ScriptExhausted(
                    f"script {script.script_id!r} exhausted for conversation {key!r}"
                )
            return self._message(self._demo_message, [], messages, script.script_id)
        entry = script.entries[cursor]
        self._cursors[key] = cursor + 1
        if entry.raise_mode is not None:
            raise ModelUnavailable(entry.raise_mode, provider="fake", model=script.script_id)
        specs: list[ToolCallSpec] = []
        if entry.call is not None:
            specs.append(entry.call)
        specs.extend(entry.calls)
        tool_calls = [
            self._tool_call(spec, messages, index) for index, spec in enumerate(specs, start=1)
        ]
        say = (
            _interpolate_say(entry.say, messages, label=f"script {script.script_id!r}")
            if entry.say is not None
            else ""
        )
        return self._message(say, tool_calls, messages, script.script_id)

    def _tool_call(
        self, spec: ToolCallSpec, messages: Sequence[BaseMessage], index: int
    ) -> ToolCall:
        self._call_counter += 1
        call_id = self._call_id_factory(self._call_counter)
        resolved = _resolve_value(dict(spec.args), messages, label=f"tool {spec.tool}")
        if not isinstance(resolved, dict):
            raise ScriptError(f"tool {spec.tool}: arguments must be a mapping")
        return {"name": spec.tool, "args": resolved, "id": call_id, "type": "tool_call"}

    @staticmethod
    def _message(
        content: str,
        tool_calls: list[ToolCall],
        messages: Sequence[BaseMessage],
        model: str,
    ) -> AIMessage:
        input_text = "\n".join(_message_text(message) for message in messages)
        output_text = content + json.dumps(
            [call["args"] for call in tool_calls], ensure_ascii=False, sort_keys=True
        )
        usage: UsageMetadata = {
            "input_tokens": _estimate_tokens(input_text),
            "output_tokens": _estimate_tokens(output_text),
            "total_tokens": _estimate_tokens(input_text) + _estimate_tokens(output_text),
        }
        return AIMessage(
            content=content,
            tool_calls=tool_calls,
            usage_metadata=usage,
            response_metadata={"model": model, "provider": "fake"},
        )


class ScriptedChatModel(BaseChatModel):
    """LangChain chat model that replays a :class:`ScriptRuntime`."""

    _runtime: ScriptRuntime = PrivateAttr()

    def __init__(self, runtime: ScriptRuntime, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._runtime = runtime

    @property
    def _llm_type(self) -> str:
        return "clinic-scripted"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"runtime": "scripted", "default_script": self._runtime.default_script}

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | object],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        del tool_choice
        bound_tool_names = [_tool_name(tool) for tool in tools]
        return self.bind(bound_tool_names=bound_tool_names, **kwargs)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del stop, run_manager
        conversation_id = kwargs.get("conversation_id")
        bound_tools = kwargs.get("bound_tool_names") or ()
        message = self._runtime.next_message(
            messages,
            conversation_id=str(conversation_id) if conversation_id is not None else None,
            bound_tools=[str(name) for name in bound_tools],
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop, None, **kwargs)


class FakeSummaryChatModel(BaseChatModel):
    """Deterministic summary model that never consumes a script entry."""

    _summary_text: str = PrivateAttr(default=MSG.summary)

    def __init__(self, summary_text: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._summary_text = summary_text or MSG.summary

    @property
    def _llm_type(self) -> str:
        return "clinic-fake-summary"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del messages, stop, run_manager, kwargs
        message = AIMessage(
            content=self._summary_text,
            usage_metadata={
                "input_tokens": 0,
                "output_tokens": _estimate_tokens(self._summary_text),
                "total_tokens": _estimate_tokens(self._summary_text),
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop, None, **kwargs)


class FakeChatModelAdapter:
    """``ChatModelPort`` adapter over scripted and summary fake models."""

    def __init__(
        self,
        runtime: ScriptRuntime,
        *,
        summary_text: str | None = None,
        model_name: str | None = None,
    ) -> None:
        self._runtime = runtime
        self._summary_text = summary_text or MSG.summary
        self._model_name = model_name or runtime.default_script or "scripted"

    def chat_model(self, purpose: str = "agent") -> BaseChatModel:
        """Return the agent model or the deterministic summary model."""
        if purpose == "summary":
            return FakeSummaryChatModel(self._summary_text)
        return ScriptedChatModel(self._runtime)

    def describe(self) -> ModelInfo:
        """Describe the fake provider."""
        return ModelInfo(provider="fake", model=self._model_name, purpose="agent")

    async def health(self) -> ModelHealth:
        """The fake model is always reachable."""
        return ModelHealth(
            ok=True,
            provider="fake",
            model=self._model_name,
            reachable=True,
            model_present=True,
            detail="deterministic scripted model",
            latency_ms=0.0,
        )

    def use_script(self, conversation_id: str, script_id: str) -> None:
        """Select a script for one conversation (used by the simulator/eval)."""
        self._runtime.use_script(conversation_id, script_id)
