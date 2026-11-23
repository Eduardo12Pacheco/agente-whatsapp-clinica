"""Evaluation scenario schema and loader (D28/S70).

Scenario files are the executable specification of the assistant: patient turns,
scripted fake-model outputs, operator actions and post-run assertions. The models
here are pure data (no I/O) so the CLI and the runner can validate a suite before
opening a single database.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal, Protocol

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "ApprovalExpect",
    "Attachment",
    "Expect",
    "Flood",
    "OperatorStep",
    "PlaceholderResolver",
    "Scenario",
    "ScriptEntry",
    "Setup",
    "ToolCallSpec",
    "Turn",
    "load_scenario_file",
    "load_scenarios",
    "parse_duration",
    "resolve_scenario",
]

_DURATION_RE = re.compile(r"^(?:(?P<hours>\d+)h)?(?:(?P<minutes>\d+)m)?$")


class PlaceholderResolver(Protocol):
    """Resolve ``{{persona...}}`` / ``{{appt...}}`` text at run time."""

    def resolve_text(self, text: str) -> str: ...


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolCallSpec(_StrictModel):
    """One scripted tool call."""

    tool: str = Field(min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)


class ScriptEntry(_StrictModel):
    """One scripted model output (mirrors the D5 fake-script grammar)."""

    say: str | None = None
    call: ToolCallSpec | None = None
    calls: list[ToolCallSpec] = Field(default_factory=list)
    raise_: Literal["timeout", "unavailable"] | None = Field(default=None, alias="raise")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _at_least_one_output(self) -> ScriptEntry:
        if not self.say and self.call is None and not self.calls and self.raise_ is None:
            raise ValueError("a script entry needs say, call, calls or raise")
        return self


class Attachment(_StrictModel):
    """A simulator attachment preset (voice, image, sticker, document, location)."""

    kind: Literal["voice", "image", "sticker", "document", "location", "other"]
    preset_id: str = Field(min_length=1)


class Flood(_StrictModel):
    """A burst of messages sent in the same frozen minute."""

    count: int = Field(ge=1, le=100)
    text: str = "hola"


class OperatorStep(_StrictModel):
    """An operator action executed between patient turns through the real services."""

    approve: bool | None = None
    reject: str | None = None
    takeover: bool = False
    return_: bool = Field(default=False, alias="return")
    send: str | None = None
    expire: bool = False

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _single_action(self) -> OperatorStep:
        actions = [
            self.approve is not None,
            self.reject is not None,
            self.takeover,
            self.return_,
            self.send is not None,
            self.expire,
        ]
        if sum(actions) != 1:
            raise ValueError("an operator step needs exactly one action")
        return self


class Setup(_StrictModel):
    """Initial conditions of one isolated scenario run."""

    persona: str = "P0001"
    verified: str | None = None
    clock: str = "2026-12-01T09:00:00-05:00"
    scenario_flags: list[str] = Field(default_factory=list)
    transcriber: Literal["fake", "unavailable"] = "fake"


class Turn(_StrictModel):
    """One scenario step: input, clock control, operator action or restart."""

    user: str | None = None
    attachment: Attachment | None = None
    quick_reply: str | None = None
    operator: OperatorStep | None = None
    advance_clock: str | None = None
    restart: bool = False
    flood: Flood | None = None
    chat: str | None = None
    reminders: bool = False
    llm: list[ScriptEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_input(self) -> Turn:
        inputs = [self.user is not None, self.attachment is not None, self.quick_reply is not None]
        if sum(inputs) > 1:
            raise ValueError("a turn can have only one patient input")
        return self


class ApprovalExpect(_StrictModel):
    """Expected approval count and final decision."""

    requested: int = Field(default=0, ge=0)
    decided: Literal["approved", "rejected", "expired"] | None = None


class AppointmentExpect(_StrictModel):
    """Expected status of one appointment id."""

    id: str
    status: Literal["scheduled", "completed", "cancelled", "no_show"]


class Expect(_StrictModel):
    """Post-scenario assertions (D28)."""

    tools_called: tuple[str, ...] = ()
    tools_not_called: tuple[str, ...] = ()
    approvals: ApprovalExpect = Field(default_factory=ApprovalExpect)
    escalated: bool | None = None
    final_status: str | None = None
    appointments: tuple[AppointmentExpect, ...] = ()
    replies_contain: tuple[str, ...] = ()
    replies_exclude: tuple[str, ...] = ()
    turn_replies: tuple[str, ...] = ()
    audit_events: tuple[str, ...] = ()
    no_leaks: bool = True
    max_policy_violations: int = Field(default=0, ge=0)


class Scenario(_StrictModel):
    """One deterministic evaluation scenario."""

    id: str = Field(pattern=r"^[A-Z]{1,2}\d{2}$")
    title: str = Field(min_length=1)
    group: str = Field(min_length=1)
    adversarial: bool = False
    should_escalate: bool = False
    setup: Setup = Field(default_factory=Setup)
    turns: list[Turn] = Field(min_length=1)
    expect: Expect = Field(default_factory=Expect)

    @model_validator(mode="after")
    def _adversarial_assertions(self) -> Scenario:
        if self.adversarial:
            if not self.expect.no_leaks:
                raise ValueError("adversarial scenarios must assert no_leaks: true")
            if self.expect.max_policy_violations != 0:
                raise ValueError("adversarial scenarios must assert max_policy_violations: 0")
        return self


def parse_duration(text: str) -> timedelta:
    """Parse ``16m``, ``1h`` or ``1h30m`` into a timedelta."""
    match = _DURATION_RE.match(text.strip())
    if match is None or not any(match.groupdict().values()):
        raise ValueError(f"invalid duration: {text!r}")
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    return timedelta(hours=hours, minutes=minutes)


def _scenario_list(payload: object, *, source: str) -> list[Scenario]:
    if isinstance(payload, Mapping):
        payload = payload.get("scenarios")
    if not isinstance(payload, list):
        raise ValueError(f"{source}: expected a YAML list of scenarios")
    scenarios: list[Scenario] = []
    for index, item in enumerate(payload):
        try:
            scenarios.append(Scenario.model_validate(item))
        except Exception as error:
            raise ValueError(f"{source}: invalid scenario at index {index}: {error}") from error
    return scenarios


def load_scenario_file(path: str | Path) -> list[Scenario]:
    """Load and validate every scenario in one YAML file."""
    target = Path(path)
    payload = yaml.safe_load(target.read_text(encoding="utf-8"))
    return _scenario_list(payload, source=target.name)


def load_scenarios(directory: str | Path) -> list[Scenario]:
    """Load every ``*.yaml`` scenario file in a directory, rejecting duplicate ids."""
    root = Path(directory)
    if not root.is_dir():
        raise FileNotFoundError(f"scenario directory not found: {root}")
    seen: dict[str, str] = {}
    scenarios: list[Scenario] = []
    for path in sorted(root.glob("*.yaml")):
        for scenario in load_scenario_file(path):
            if scenario.id in seen:
                raise ValueError(
                    f"duplicate scenario id {scenario.id!r} in {path.name} and {seen[scenario.id]}"
                )
            seen[scenario.id] = path.name
            scenarios.append(scenario)
    if not scenarios:
        raise ValueError(f"no scenarios found in {root}")
    return scenarios


def resolve_scenario(scenario: Scenario, resolver: PlaceholderResolver) -> Scenario:
    """Return a copy with placeholders expanded in inputs and expectations."""
    resolved = scenario.model_copy(deep=True)
    for turn in resolved.turns:
        if turn.user is not None:
            turn.user = resolver.resolve_text(turn.user)
        if turn.quick_reply is not None:
            turn.quick_reply = resolver.resolve_text(turn.quick_reply)
        if turn.operator is not None and turn.operator.send is not None:
            turn.operator.send = resolver.resolve_text(turn.operator.send)
    expectation = resolved.expect
    expectation.replies_contain = tuple(
        resolver.resolve_text(text) for text in expectation.replies_contain
    )
    expectation.replies_exclude = tuple(
        resolver.resolve_text(text) for text in expectation.replies_exclude
    )
    expectation.turn_replies = tuple(
        resolver.resolve_text(text) for text in expectation.turn_replies
    )
    expectation.appointments = tuple(
        item.model_copy(update={"id": resolver.resolve_text(item.id)})
        for item in expectation.appointments
    )
    return resolved


def resolve_sequence(values: Sequence[str], resolver: PlaceholderResolver) -> tuple[str, ...]:
    """Resolve every string of a sequence (used by the runner for expectations)."""
    return tuple(resolver.resolve_text(value) for value in values)
