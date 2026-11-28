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

__all__ = ["TraceRecorder", "new_run_context", "summary_text", "traced", "turn_decision"]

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


def _tool_names(result: Mapping[str, Any]) -> list[str]:
    names: list[str] = []
    for message in result.get("messages") or []:
        for call in getattr(message, "tool_calls", None) or []:
            name = call.get("name") if isinstance(call, Mapping) else None
            if name:
                names.append(str(name))
    return names


def _approval_events(result: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [
        event
        for event in result.get("events") or []
        if isinstance(event, Mapping) and event.get("type") == "approval"
    ]


def _step_data(  # noqa: PLR0911 - one explicit projection per node
    name: str, state: Mapping[str, Any], result: Mapping[str, Any]
) -> dict[str, Any]:
    """Compact, PII-free projection shown by the operator console (T28)."""
    match name:
        case "ingest":
            return {
                "input_source": state.get("input_source") or "text",
                "input_kind": state.get("input_kind") or "text",
            }
        case "input_guard":
            guardrail = result.get("guardrail")
            payload = guardrail if isinstance(guardrail, Mapping) else {}
            return {
                "intent": result.get("intent"),
                "route": payload.get("route") or "agent",
                "guardrails": [
                    str(item.get("code"))
                    for item in payload.get("results") or []
                    if isinstance(item, Mapping) and item.get("code")
                ],
            }
        case "prepare_forced":
            return {
                "intent": result.get("intent"),
                "forced_tools": [
                    str(item.get("name"))
                    for item in result.get("forced_tool_calls") or []
                    if isinstance(item, Mapping) and item.get("name")
                ],
            }
        case "canned_reply":
            return {"intent": result.get("intent"), "canned": True}
        case "agent":
            return {
                "intent": result.get("intent"),
                "iterations": int(result.get("iterations") or 0),
                "tool_calls": _tool_names(result),
                "model_error": "unresolved_streak" in result,
            }
        case "tool_gate":
            return {"tool_calls": _tool_names(result)}
        case "approval_gate":
            events = _approval_events(result)
            last = events[-1] if events else {}
            return {
                "decision": last.get("decision"),
                "tool": last.get("tool"),
            }
        case "compose_reply":
            return {"intent": result.get("intent"), "forced_reply": True}
        case "output_guard":
            blocked = any(
                isinstance(event, Mapping)
                and event.get("type") == "policy"
                and event.get("decision") == "blocked_output"
                for event in result.get("events") or []
            )
            return {"blocked": blocked, "risk_score": int(result.get("risk_score") or 0)}
        case "escalation":
            handoff = result.get("handoff")
            payload = handoff if isinstance(handoff, Mapping) else {}
            return {"handoff": bool(payload), "reason": payload.get("reason")}
        case "finish":
            return {
                "notice_added": bool(result.get("notice_sent")),
                "trimmed": state.get("summary") != result.get("summary"),
            }
        case _:
            return {}


def _step_summary(name: str, data: Mapping[str, Any]) -> str:  # noqa: PLR0911 - one per node
    """Short English technical summary; the UI renders Spanish labels."""
    match name:
        case "ingest":
            return f"input: {data.get('input_source')} {data.get('input_kind')}"
        case "input_guard":
            codes = ", ".join(str(item) for item in data.get("guardrails") or []) or "none"
            return f"guardrails: {codes} · route: {data.get('route')}"
        case "prepare_forced":
            tools = ", ".join(str(item) for item in data.get("forced_tools") or []) or "none"
            return f"forced tools: {tools}"
        case "canned_reply":
            return f"canned reply: {data.get('intent')}"
        case "agent":
            tools = ", ".join(str(item) for item in data.get("tool_calls") or []) or "none"
            return f"intent: {data.get('intent')} · tools: {tools}"
        case "tool_gate":
            tools = ", ".join(str(item) for item in data.get("tool_calls") or []) or "none"
            return f"tools: {tools}"
        case "approval_gate":
            return f"approval: {data.get('decision') or 'completed'}"
        case "compose_reply":
            return f"composed reply: {data.get('intent')}"
        case "output_guard":
            return "output blocked" if data.get("blocked") else "output clean"
        case "escalation":
            return f"handoff: {data.get('reason')}" if data.get("handoff") else "no escalation"
        case "finish":
            return "reply committed"
        case _:
            return "completed"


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
            before = len(recorder.steps)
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
            data = _step_data(name, state, result)
            if len(recorder.steps) > before:
                # Nodes such as tool_gate record one step per tool call and are
                # more precise than a generic "node finished" row.
                return result
            recorder.add_step(
                name,
                duration_ms=(time.perf_counter() - started) * 1000,
                summary=_step_summary(name, data),
                data=data,
            )
            return result

        return wrapper

    return decorate


def _find_step(steps: list[dict[str, Any]], node: str, **data_match: Any) -> int | None:
    for index, step in enumerate(steps):
        if step.get("node") != node:
            continue
        data = step.get("data") or {}
        if all(data.get(key) == value for key, value in data_match.items()):
            return index
    return None


def _intent_confidence(
    value: Mapping[str, Any], *, tools: list[dict[str, Any]], route: str
) -> float | None:
    """Honest confidence for the intent chip (T28).

    Retrieval-backed intents use the retrieval confidence. Deterministic
    intents (guardrail routes or a tool the gate executed) are pinned at 1.0;
    a free model answer without retrieval has no measured confidence (``None``).
    """
    retrieval = value.get("retrieval")
    if isinstance(retrieval, Mapping):
        confidence = retrieval.get("confidence")
        if isinstance(confidence, int | float):
            return round(float(confidence), 2)
    if value.get("intent") and (tools or route in {"forced", "canned", "emergency"}):
        return 1.0
    return None


def turn_decision(value: Mapping[str, Any], recorder: TraceRecorder) -> dict[str, Any]:
    """Build the compact decision chain of one graph turn (T28).

    Everything here is derived from the persisted trace and the run state, so a
    reply bubble can link each chip to its trace step without a second query.
    """
    steps = recorder.steps
    guard_index = _find_step(steps, "input_guard")
    ingest_index = _find_step(steps, "ingest")
    intent_index = _find_step(steps, "agent") or guard_index
    output_index = (
        _find_step(steps, "output_guard")
        or _find_step(steps, "approval_gate")
        or (len(steps) - 1 if steps else None)
    )
    guard_data = dict(steps[guard_index].get("data") or {}) if guard_index is not None else {}
    output_data = dict(steps[output_index].get("data") or {}) if output_index is not None else {}
    route = str(guard_data.get("route") or "agent")

    raw_decisions = recorder.policy.get("decisions") or []
    tools: list[dict[str, Any]] = []
    for decision in raw_decisions:
        if not isinstance(decision, Mapping):
            continue
        tool = str(decision.get("tool") or "")
        outcome = str(decision.get("decision") or "")
        step = _find_step(steps, "tool_gate", tool=tool, decision=outcome)
        if step is None:
            step = _find_step(steps, "approval_gate", tool=tool)
        tools.append(
            {
                "tool": tool,
                "decision": outcome,
                "rule": decision.get("rule"),
                "code": decision.get("code"),
                "step": step,
            }
        )

    verification = value.get("verification")
    status = (
        str(verification.get("status") or "anonymous")
        if isinstance(verification, Mapping)
        else "anonymous"
    )
    identity_step = next(
        (
            tool["step"]
            for tool in tools
            if tool["tool"] == "verify_identity" and tool["step"] is not None
        ),
        None,
    )
    return {
        "run_id": recorder.run_id,
        "turn_id": value.get("turn_id"),
        "intent": value.get("intent"),
        "intent_confidence": _intent_confidence(value, tools=tools, route=route),
        "guardrail": {
            "route": route,
            "guardrails": [str(item) for item in guard_data.get("guardrails") or []],
        },
        "verification": {"status": status},
        "tools": tools,
        "steps": {
            "guard": guard_index,
            "intent": intent_index,
            "identity": identity_step if identity_step is not None else ingest_index,
            "output": output_index,
        },
        "risk_score": int(value.get("risk_score") or 0),
        "blocked": bool(output_data.get("blocked")),
    }
