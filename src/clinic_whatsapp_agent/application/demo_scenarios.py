"""Bundled simulator demo scenarios and their typed schema (D19/T17).

A scenario may declare ``min_clock`` (naive clinic-local ISO time). The
simulator route advances a demo clock to that instant before the first message
of the conversation so approval-path demos stay deterministic (A2).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from functools import lru_cache
from importlib.resources import files
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

__all__ = [
    "DemoAttachment",
    "DemoScenario",
    "DemoScenarioError",
    "DemoScenarioMessage",
    "load_demo_scenarios",
    "scenario_by_id",
]


class DemoScenarioError(RuntimeError):
    """Raised when the bundled demo scenarios are missing or malformed."""


class DemoAttachment(BaseModel):
    """One attachment preset selected by a scripted scenario message."""

    model_config = ConfigDict(extra="forbid")
    kind: str
    preset_id: str


class DemoScenarioMessage(BaseModel):
    """One patient turn of a demo scenario (text, quick reply or attachment)."""

    model_config = ConfigDict(extra="forbid")
    text: str | None = None
    attachment: DemoAttachment | None = None
    quick_reply: str | None = None
    delay_ms: int = Field(default=400, ge=0, le=60_000)


class DemoScenario(BaseModel):
    """A click-to-play simulator conversation with its fake script."""

    model_config = ConfigDict(extra="forbid")
    id: str
    title: str
    description: str
    persona: str
    fake_script: str
    messages: list[DemoScenarioMessage] = Field(default_factory=list)
    min_clock: datetime | None = None

    @field_validator("min_clock")
    @classmethod
    def _local_minute(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("min_clock must be a naive clinic-local ISO time")
        return value


def _parse(raw: Mapping[str, Any]) -> DemoScenario:
    try:
        return DemoScenario.model_validate(dict(raw))
    except Exception as error:  # pydantic.ValidationError -> stable domain error
        raise DemoScenarioError(f"invalid demo scenario: {error}") from error


@lru_cache(maxsize=1)
def _load() -> dict[str, DemoScenario]:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath("demo_scenarios.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
    entries = data.get("scenarios") if isinstance(data, Mapping) else None
    if not isinstance(entries, list):
        raise DemoScenarioError("demo_scenarios.yaml must contain a scenarios list")
    scenarios: dict[str, DemoScenario] = {}
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise DemoScenarioError("each demo scenario must be a mapping")
        scenario = _parse(entry)
        if scenario.id in scenarios:
            raise DemoScenarioError(f"duplicate demo scenario id: {scenario.id}")
        scenarios[scenario.id] = scenario
    return scenarios


def load_demo_scenarios() -> dict[str, DemoScenario]:
    """Return every bundled scenario indexed by id (fresh dict, cached models)."""
    return dict(_load())


def scenario_by_id(scenario_id: str | None) -> DemoScenario | None:
    """Return one scenario or ``None`` when the id is unknown."""
    if not scenario_id:
        return None
    return _load().get(scenario_id)
