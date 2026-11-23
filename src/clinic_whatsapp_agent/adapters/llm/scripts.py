"""Deterministic fake-model scripts (D5).

Scripts are YAML documents with a ``script_id`` and an ordered ``entries`` list.
Entries say text, call one or more tools, optionally say text afterwards, or
raise a synthetic model failure. ``{{persona...}}`` / ``{{appt...}}``
placeholders are resolved once at load time by a :class:`ScriptContext`;
``${last_tool...}`` / ``${tool.<name>...}`` and ``$last_tool...`` /
``$tool.<name>...`` references are resolved at call time from the most recent
``ToolMessage`` in the conversation.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

__all__ = [
    "AppointmentResolver",
    "MappingAppointmentResolver",
    "MappingPersonaResolver",
    "PersonaResolver",
    "Script",
    "ScriptContext",
    "ScriptEntry",
    "ScriptError",
    "ScriptExhausted",
    "ScriptNotFound",
    "ToolCallSpec",
    "load_script_file",
    "load_script_text",
    "load_scripts_dir",
]

_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*(?P<scope>persona|appt)\.(?P<identifier>[A-Za-z0-9_]+)\."
    r"(?P<path>[A-Za-z0-9_.]+)\s*\}\}"
)
_TOOL_REFERENCE_RE = re.compile(
    r"\$\{(?P<source>last_tool|tool\.[A-Za-z_][A-Za-z0-9_]*)\.(?P<path>[^}]+)\}"
)
_RAISE_MODES = Literal["timeout", "unavailable"]


class ScriptError(RuntimeError):
    """A script is invalid, references a missing value or is exhausted."""


class ScriptNotFound(ScriptError):
    """No script is configured for the requested conversation."""


class ScriptExhausted(ScriptError):
    """The scripted model has no entries left (strict mode)."""


class PersonaResolver(Protocol):
    """Resolve a persona id to its fields (bundled YAML or the seeded DB)."""

    def get_persona(self, persona_id: str) -> Mapping[str, object] | None: ...


class AppointmentResolver(Protocol):
    """Resolve the next appointment of a patient for script placeholders."""

    def get_next_appointment(self, patient_id: str) -> Mapping[str, object] | None: ...


@dataclass(frozen=True, slots=True)
class MappingPersonaResolver:
    """In-memory persona resolver used by tests and the fake-model adapter."""

    personas: Mapping[str, Mapping[str, object]]

    def get_persona(self, persona_id: str) -> Mapping[str, object] | None:
        return self.personas.get(persona_id)


@dataclass(frozen=True, slots=True)
class MappingAppointmentResolver:
    """In-memory appointment resolver (``patient_id -> appointment dict``)."""

    appointments: Mapping[str, Mapping[str, object]]

    def get_next_appointment(self, patient_id: str) -> Mapping[str, object] | None:
        return self.appointments.get(patient_id)


def _lookup(data: object, path: str, *, label: str) -> object:
    current = data
    for segment in path.split("."):
        if isinstance(current, Mapping):
            if segment not in current:
                raise ScriptError(f"{label}: missing path segment {segment!r} in {path!r}")
            current = current[segment]
            continue
        if isinstance(current, list):
            try:
                index = int(segment)
            except ValueError as exc:
                raise ScriptError(f"{label}: {segment!r} is not a list index") from exc
            if index < 0 or index >= len(current):
                raise ScriptError(f"{label}: list index {index} out of range for {path!r}")
            current = current[index]
            continue
        raise ScriptError(f"{label}: cannot descend into {type(current).__name__} at {path!r}")
    return current


@dataclass(frozen=True, slots=True)
class ScriptContext:
    """Resolvers used to expand ``{{...}}`` placeholders at load time."""

    personas: PersonaResolver | None = None
    appointments: AppointmentResolver | None = None

    def resolve_text(self, text: str, *, label: str) -> str:
        """Expand every placeholder in ``text`` or raise :class:`ScriptError`."""

        def replace(match: re.Match[str]) -> str:
            scope = match.group("scope")
            identifier = match.group("identifier")
            path = match.group("path")
            value = self._resolve(scope, identifier, path, label=label)
            return _stringify(value)

        return _PLACEHOLDER_RE.sub(replace, text)

    def _resolve(self, scope: str, identifier: str, path: str, *, label: str) -> object:
        if scope == "persona":
            if self.personas is None:
                raise ScriptError(f"{label}: no persona resolver configured for {identifier!r}")
            persona = self.personas.get_persona(identifier)
            if persona is None:
                raise ScriptError(f"{label}: persona {identifier!r} not found")
            return _lookup(persona, path, label=f"{label}: persona {identifier}")
        if scope == "appt":
            if self.appointments is None:
                raise ScriptError(f"{label}: no appointment resolver configured")
            appointment = self.appointments.get_next_appointment(identifier)
            if appointment is None:
                raise ScriptError(f"{label}: no upcoming appointment for patient {identifier!r}")
            if not path.startswith("next."):
                raise ScriptError(f"{label}: appointment placeholders must start with 'next.'")
            return _lookup(appointment, path.removeprefix("next."), label=f"{label}: appt")
        raise ScriptError(f"{label}: unknown placeholder scope {scope!r}")


def _stringify(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True, slots=True)
class ToolCallSpec:
    """One scripted tool call."""

    tool: str
    args: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScriptEntry:
    """One scripted model output."""

    say: str | None = None
    call: ToolCallSpec | None = None
    calls: tuple[ToolCallSpec, ...] = ()
    raise_mode: _RAISE_MODES | None = None


@dataclass(frozen=True, slots=True)
class Script:
    """A validated, placeholder-expanded fake-model script."""

    script_id: str
    entries: tuple[ScriptEntry, ...]
    source: str = "<memory>"


class _ToolCallSpecModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)


class _ScriptEntryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    say: str | None = None
    call: _ToolCallSpecModel | None = None
    calls: list[_ToolCallSpecModel] | None = None
    raise_mode: Literal["timeout", "unavailable"] | None = Field(default=None, alias="raise")


def _resolve_structure(value: object, context: ScriptContext, *, label: str) -> object:
    if isinstance(value, str):
        return context.resolve_text(value, label=label)
    if isinstance(value, list):
        return [_resolve_structure(item, context, label=label) for item in value]
    if isinstance(value, dict):
        return {
            str(key): _resolve_structure(item, context, label=label) for key, item in value.items()
        }
    return value


def _to_tool_call(spec: _ToolCallSpecModel, context: ScriptContext, *, label: str) -> ToolCallSpec:
    resolved = _resolve_structure(dict(spec.args), context, label=label)
    if not isinstance(resolved, dict):
        raise ScriptError(f"{label}: tool args must be a mapping")
    return ToolCallSpec(tool=spec.tool, args=resolved)


def _to_entry(spec: _ScriptEntryModel, context: ScriptContext, *, label: str) -> ScriptEntry:
    if spec.raise_mode is not None and (spec.call or spec.calls or spec.say is not None):
        raise ScriptError(f"{label}: a raise entry cannot contain say/call/calls")
    if spec.call is not None and spec.calls:
        raise ScriptError(f"{label}: use either 'call' or 'calls', not both")
    if spec.call is None and not spec.calls and spec.say is None and spec.raise_mode is None:
        raise ScriptError(f"{label}: entry must contain say, call, calls or raise")
    say = context.resolve_text(spec.say, label=label) if spec.say is not None else None
    call = _to_tool_call(spec.call, context, label=label) if spec.call is not None else None
    calls = tuple(_to_tool_call(item, context, label=label) for item in spec.calls or ())
    return ScriptEntry(say=say, call=call, calls=calls, raise_mode=spec.raise_mode)


def _parse_script(data: object, *, context: ScriptContext, source: str) -> Script:
    if not isinstance(data, Mapping):
        raise ScriptError(f"{source}: script document must be a mapping")
    unknown = set(data) - {"script_id", "entries"}
    if unknown:
        raise ScriptError(f"{source}: unknown top-level keys {sorted(unknown)}")
    script_id = data.get("script_id")
    if not isinstance(script_id, str) or not script_id:
        raise ScriptError(f"{source}: script_id must be a non-empty string")
    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        raise ScriptError(f"{source}: script {script_id} must have at least one entry")
    entries: list[ScriptEntry] = []
    for index, raw in enumerate(raw_entries):
        label = f"{source}: script {script_id} entry {index}"
        try:
            spec = _ScriptEntryModel.model_validate(raw)
        except ValidationError as exc:
            raise ScriptError(f"{label}: {exc}") from exc
        entries.append(_to_entry(spec, context, label=label))
    return Script(script_id=script_id, entries=tuple(entries), source=source)


def load_script_text(
    text: str,
    *,
    context: ScriptContext | None = None,
    source: str = "<text>",
) -> Script:
    """Parse and validate a script from YAML text."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ScriptError(f"{source}: invalid YAML: {exc}") from exc
    return _parse_script(data, context=context or ScriptContext(), source=source)


def load_script_file(path: str | Path, *, context: ScriptContext | None = None) -> Script:
    """Load one script file; validation errors name the file and entry index."""
    script_path = Path(path)
    try:
        text = script_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScriptError(f"{script_path}: cannot read script: {exc}") from exc
    return load_script_text(text, context=context, source=str(script_path))


def load_scripts_dir(
    directory: str | Path, *, context: ScriptContext | None = None
) -> dict[str, Script]:
    """Load every ``*.yaml`` script in a directory, keyed by ``script_id``."""
    root = Path(directory)
    if not root.is_dir():
        raise ScriptError(f"{root}: scripts directory does not exist")
    scripts: dict[str, Script] = {}
    for path in sorted(root.glob("*.yaml")):
        script = load_script_file(path, context=context)
        if script.script_id in scripts:
            raise ScriptError(f"{path}: duplicate script_id {script.script_id!r}")
        scripts[script.script_id] = script
    return scripts
