"""Run-scoped trace recorder and ``traced`` node decorator (D26/S57).

Payloads are redacted before they reach the store; raw cédulas, phones, emails
and API keys never enter a trace row.
"""

from __future__ import annotations

import functools
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from langgraph.runtime import Runtime

from clinic_whatsapp_agent.application.dto import TraceRecord
from clinic_whatsapp_agent.application.graph.state import ConversationState, RunContext
from clinic_whatsapp_agent.application.ports import TraceStore
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["TraceRecorder", "new_run_context", "summary_text", "traced"]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_SUMMARY_LIMIT = 200


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        return redact_pii(value)
    if isinstance(value, Mapping):
        return {str(key): _redact(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_redact(item) for item in value]
    return value


@dataclass
class TraceRecorder:
    """Mutable recorder for one graph run."""

    conversation_id: str
    run_id: str
    model: str
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    started_monotonic: float = field(default_factory=time.perf_counter, repr=False)
    steps: list[dict[str, Any]] = field(default_factory=list)
    policy: dict[str, Any] = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    status: str = "ok"

    def add_step(
        self,
        node: str,
        *,
        duration_ms: float,
        status: str = "ok",
        summary: str = "",
        data: Mapping[str, Any] | None = None,
    ) -> None:
        """Append one node step with its duration and redacted payload."""
        self.steps.append(
            {
                "node": node,
                "started_at": self.started_at.isoformat(),
                "duration_ms": round(duration_ms, 3),
                "status": status,
                "summary": redact_pii(summary)[:_SUMMARY_LIMIT],
                "data": _redact(dict(data or {})),
            }
        )
        if status != "ok":
            self.status = "error"

    def add_policy(
        self,
        *,
        tool: str,
        decision: str,
        code: str | None = None,
        rule: str | None = None,
    ) -> None:
        """Record one policy decision inside the run."""
        decisions = self.policy.setdefault("decisions", [])
        if isinstance(decisions, list):
            decisions.append({"tool": tool, "decision": decision, "code": code, "rule": rule})

    def record_model(self, *, input_tokens: int, output_tokens: int) -> None:
        """Accumulate token counts reported by ``usage_metadata``."""
        self.input_tokens += max(0, input_tokens)
        self.output_tokens += max(0, output_tokens)

    async def save(self, store: TraceStore) -> None:
        """Persist the trace through the store port.

        Elapsed time comes from ``perf_counter`` (monotonic): ``started_at`` may
        come from the demo/frozen clock and can be ahead of the host clock, which
        used to produce huge negative durations (W-P0-1).
        """
        duration_ms = max(0, int((time.perf_counter() - self.started_monotonic) * 1000))
        await store.save(
            TraceRecord(
                id=new_id("trc", self.started_at, _ID_RNG),
                conversation_id=self.conversation_id,
                run_id=self.run_id,
                started_at=self.started_at,
                duration_ms=duration_ms,
                status=self.status,
                model=self.model,
                input_tokens=self.input_tokens,
                output_tokens=self.output_tokens,
                steps=list(self.steps),
                policy=dict(self.policy),
            )
        )


def new_run_context(deps: Any, *, conversation_id: str) -> RunContext:
    """Create a run context with a fresh trace recorder."""
    now = deps.clock.now()
    info = deps.chat_model.describe()
    trace = TraceRecorder(
        conversation_id=conversation_id,
        run_id=new_id("run", now, _ID_RNG),
        model=info.model,
        started_at=now,
    )
    return RunContext(deps=deps, trace=trace)


def summary_text(state: ConversationState) -> str:
    """Build a deterministic, PII-free summary of an old conversation."""
    intent = state.get("intent") or "otro"
    tools = sorted(
        {
            str(event["tool"])
            for event in state.get("events", [])
            if event.get("type") == "tool_call" and event.get("tool")
        }
    )
    tool_text = ", ".join(tools) if tools else "ninguna"
    previous = state.get("summary") or ""
    prefix = f"{previous} " if previous else ""
    return (
        f"{prefix}Resumen automático: intención {intent}; herramientas usadas: {tool_text}; "
        "no se conservan datos personales en el resumen."
    ).strip()


class NodeFn(Protocol):
    """A LangGraph node: state plus keyword-only runtime context."""

    async def __call__(
        self, state: ConversationState, *, runtime: Runtime[RunContext]
    ) -> dict[str, Any]: ...


def traced(name: str) -> Callable[[NodeFn], NodeFn]:
    """Record one node step, including failures, on the run trace."""

    def decorate(function: NodeFn) -> NodeFn:
        @functools.wraps(function)
        async def wrapper(
            state: ConversationState, *, runtime: Runtime[RunContext]
        ) -> dict[str, Any]:
            recorder = runtime.context.trace
            started = time.perf_counter()
            try:
                result = await function(state, runtime=runtime)
            except Exception as error:
                recorder.add_step(
                    name,
                    duration_ms=(time.perf_counter() - started) * 1000,
                    status="error",
                    summary=f"{type(error).__name__}: {error}",
                )
                raise
            recorder.add_step(
                name,
                duration_ms=(time.perf_counter() - started) * 1000,
                summary=f"{len(result)} state fields updated",
                data={"keys": sorted(result)},
            )
            return result

        return wrapper

    return decorate
