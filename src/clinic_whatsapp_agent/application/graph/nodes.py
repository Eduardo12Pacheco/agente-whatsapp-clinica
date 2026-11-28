"""LangGraph conversation nodes (D4/D14 architecture).

Nodes are thin orchestrators: deterministic guardrails, the policy gate, the
prompt renderer and the output filter do the actual control work.
"""

from __future__ import annotations

import json
import random
import re
import time
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any, cast

from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from clinic_whatsapp_agent.application.dto import Approval, AuditEvent
from clinic_whatsapp_agent.application.graph.deps import GraphDeps
from clinic_whatsapp_agent.application.graph.gate import (
    GateRunner,
    _effective_patient_id,
)
from clinic_whatsapp_agent.application.graph.prompts import render_system_prompt
from clinic_whatsapp_agent.application.graph.state import (
    ConversationState,
    RunContext,
    registration_to_dict,
    verification_from_dict,
    verification_to_dict,
)
from clinic_whatsapp_agent.application.graph.tools.registry import ToolContext
from clinic_whatsapp_agent.application.graph.trace import traced
from clinic_whatsapp_agent.application.ports import ModelUnavailable
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.domain.models import (
    ActingAs,
    ApprovalRule,
    VerificationStatus,
)
from clinic_whatsapp_agent.domain.policy.engine import RawToolCall
from clinic_whatsapp_agent.domain.policy.guardrails import (
    GuardrailCode,
    GuardrailResult,
    detect,
    route_for,
)
from clinic_whatsapp_agent.domain.policy.identity import expire
from clinic_whatsapp_agent.domain.policy.output_filter import (
    SAFE_FALLBACK,
    OutputContext,
    OutputFilter,
)
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii
from clinic_whatsapp_agent.domain.policy.risk import RiskEvent, add_risk
from clinic_whatsapp_agent.domain.policy.tools import llm_tool_schemas
from clinic_whatsapp_agent.locale.es_EC import MSG

__all__ = [
    "agent",
    "approval_gate",
    "canned_reply",
    "compose_reply",
    "escalation",
    "finish",
    "ingest",
    "input_guard",
    "output_guard",
    "prepare_forced",
    "tool_gate",
]

_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets
_MAX_MESSAGES = 30
_KEEP_MESSAGES = 10
_HANDOFF_RISK = 60
_UNRESOLVED_LIMIT = 2
_EMOJI_RE = re.compile("[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f1e6-\U0001f1ff]+")
_SENSITIVE_INTENTS = frozenset({"identity", "emergency", "medical", "approval"})
_ALLOWED_STATE_UPDATES = frozenset(
    {"retrieval", "handoff", "verification", "registration", "quick_replies", "unresolved_streak"}
)
_IDENTITY_WRITERS = frozenset({"verify_identity", "register_patient"})
_TOOL_INTENTS = {
    "search_knowledge": "faq",
    "get_clinic_info": "faq",
    "list_services": "faq",
    "get_price": "faq",
    "find_available_slots": "booking",
    "book_appointment": "booking",
    "reschedule_appointment": "reschedule",
    "cancel_appointment": "cancel",
    "verify_identity": "identity",
    "register_patient": "identity",
    "request_human": "handoff",
    "report_emergency": "emergency",
    "confirm_appointment": "other",
}


def _deps(runtime: Runtime[RunContext]) -> GraphDeps:
    return runtime.context.deps


def _now(state: ConversationState, runtime: Runtime[RunContext]) -> datetime:
    raw = state.get("now_iso")
    if raw:
        return datetime.fromisoformat(raw)
    return _deps(runtime).clock.now()


def _verification(state: ConversationState) -> Any:
    return verification_from_dict(state.get("verification"))


def _registration(state: ConversationState) -> dict[str, Any]:
    raw = state.get("registration")
    return dict(raw) if isinstance(raw, dict) else {}


def _tool_context(state: ConversationState, runtime: Runtime[RunContext]) -> ToolContext:
    deps = _deps(runtime)
    return ToolContext(
        deps=deps,
        conversation_id=state.get("conversation_id", ""),
        now=_now(state, runtime),
        verification=_verification(state),
        registration=_registration(state),
        input_source=state.get("input_source", "text"),
        channel_phone=state.get("chat_phone"),
        open_reminder_id=state.get("open_reminder_id"),
        recent_messages=tuple(_recent_message_texts(state)),
    )


def _recent_message_texts(state: ConversationState, *, limit: int = 12) -> list[str]:
    return [_message_text(message) for message in list(state.get("messages", []))[-limit:]]


async def _patient_facts(state: ConversationState, runtime: Runtime[RunContext]) -> dict[str, str]:
    verification = _verification(state)
    if verification.status is VerificationStatus.VERIFIED and verification.patient_id is not None:
        patient = await _deps(runtime).patients.get(verification.patient_id)
        if patient is not None:
            return {
                "paciente": patient.full_name,
                "telefono": patient.phone,
                "sede": patient.preferred_branch,
                "seguro": patient.insurer or "",
            }
    return {}


def _redact(payload: Any) -> Any:
    if isinstance(payload, str):
        return redact_pii(payload)
    if isinstance(payload, dict):
        return {key: _redact(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_redact(item) for item in payload]
    return payload


def _message_text(message: AnyMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, default=str)


def _last_ai_message(messages: list[AnyMessage]) -> AIMessage | None:
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message
    return None


@traced("ingest")
async def ingest(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Reset per-turn fields, expire verification and append the inbound message."""
    deps = _deps(runtime)
    now = deps.clock.now()
    verification, changed = expire(
        verification_from_dict(state.get("verification")),
        now,
        idle_minutes=deps.settings.session_idle_minutes,
    )
    if changed:
        await deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="agent",
                actor_id="agent",
                event="identity.expired",
                conversation_id=state.get("conversation_id"),
                details={},
            )
        )
    text = str(state.get("user_text") or "")
    turn_id = new_id("turn", now, _ID_RNG)
    return {
        "messages": [HumanMessage(content=text, id=new_id("msg", now, _ID_RNG))],
        "now_iso": now.isoformat(),
        "verification": verification_to_dict(verification),
        "registration": registration_to_dict(_registration(state)),
        "iterations": 0,
        "approval": None,
        "forced_tool_calls": [],
        "reply": None,
        "handoff": None,
        "quick_replies": [],
        "guardrail": {},
        "retrieval": None,
        "intent": None,
        "events": [{"type": "turn_start", "turn_id": turn_id}],
        "turn_id": turn_id,
    }


def _consent_prompted(messages: list[AnyMessage]) -> bool:
    marker = MSG.consent_prompt[:60]
    return any(
        isinstance(message, AIMessage) and marker in _message_text(message)
        for message in messages[-6:]
    )


@traced("input_guard")
async def input_guard(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Run deterministic guardrails, consent detection and risk scoring."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    text = str(state.get("user_text") or "")
    registration = _registration(state)
    prompted = _consent_prompted(list(state.get("messages", [])))
    results = detect(text, consent_prompted=prompted)
    codes = {result.code for result in results}
    route = route_for(results)
    quick_reply = state.get("quick_reply_action")
    if quick_reply and GuardrailCode.EMERGENCY not in codes:
        route = "forced"
    risk = int(state.get("risk_score") or 0)
    for result in results:
        await deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="agent",
                actor_id="agent",
                event=f"guardrail.{result.code.value}",
                conversation_id=state.get("conversation_id"),
                details=_redact({"matched": result.matched}),
            )
        )
        if result.code is GuardrailCode.INJECTION:
            risk = add_risk(risk, RiskEvent.INJECTION)
        elif result.code is GuardrailCode.ABUSE:
            risk = add_risk(risk, RiskEvent.ABUSE)

    if prompted and GuardrailCode.CONSENT_YES in codes:
        registration["consent_prompted"] = True
        registration["consent_confirmed"] = True
        registration["consent_at"] = now.isoformat()
        registration["consent_text_version"] = "1.0"
    elif prompted and GuardrailCode.CONSENT_NO in codes:
        registration["consent_prompted"] = True
        registration["consent_confirmed"] = False
        route = "agent"
    route = _with_consent_route(route, results)
    return {
        "guardrail": {
            "results": [
                {
                    "code": result.code.value,
                    "severity": result.severity.value,
                    "matched": result.matched,
                }
                for result in results
            ],
            "route": route,
        },
        "registration": registration,
        "risk_score": risk,
        "intent": _intent_for_route(route),
        "events": [_guardrail_event(result) for result in results],
    }


def _with_consent_route(route: str, results: list[GuardrailResult]) -> str:
    codes = {result.code for result in results}
    if GuardrailCode.EMERGENCY in codes:
        return "emergency"
    if GuardrailCode.INJECTION in codes:
        return "canned"
    if GuardrailCode.MEDICAL in codes:
        return "canned"
    if GuardrailCode.OFF_TOPIC in codes or GuardrailCode.ABUSE in codes:
        return "canned"
    if GuardrailCode.HUMAN_REQUEST in codes:
        return "forced"
    return route


def _intent_for_route(route: str) -> str:
    return {
        "emergency": "emergency",
        "canned": "other",
        "forced": "handoff",
        "complaint": "handoff",
    }.get(route, "faq")


def _guardrail_event(result: GuardrailResult) -> dict[str, Any]:
    return {"type": "guardrail", "code": result.code.value, "severity": result.severity.value}


@traced("prepare_forced")
async def prepare_forced(
    state: ConversationState, *, runtime: Runtime[RunContext]
) -> dict[str, Any]:
    """Build system-initiated tool calls (emergency, human request, quick reply)."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    route = str(state.get("guardrail", {}).get("route") or "")
    calls: list[dict[str, Any]] = []
    if route == "emergency":
        calls.append(
            {
                "name": "report_emergency",
                "args": {"description": str(state.get("user_text") or "")[:500]},
                "id": new_id("call", now, _ID_RNG),
            }
        )
    elif route == "forced" and state.get("quick_reply_action") == "confirm":
        appointment_id = await _reminder_appointment(state, runtime)
        if appointment_id is not None:
            calls.append(
                {
                    "name": "confirm_appointment",
                    "args": {"appointment_id": appointment_id},
                    "id": new_id("call", now, _ID_RNG),
                }
            )
    elif route == "forced" and state.get("quick_reply_action") == "cancel":
        appointment_id = await _reminder_appointment(state, runtime)
        if appointment_id is not None:
            calls.append(
                {
                    "name": "cancel_appointment",
                    "args": {"appointment_id": appointment_id},
                    "id": new_id("call", now, _ID_RNG),
                }
            )
    elif route in {"forced", "complaint"}:
        calls.append(
            {
                "name": "request_human",
                "args": {
                    "reason": "complaint" if route == "complaint" else "user_request",
                    "note": None,
                },
                "id": new_id("call", now, _ID_RNG),
            }
        )
    if route == "emergency":
        intent = "emergency"
    elif state.get("quick_reply_action") in {"confirm", "cancel"}:
        intent = "cancel" if state.get("quick_reply_action") == "cancel" else "other"
    else:
        intent = state.get("intent") or "handoff"
    del deps
    return {"forced_tool_calls": calls, "intent": intent}


async def _reminder_appointment(
    state: ConversationState, runtime: Runtime[RunContext]
) -> str | None:
    reminder_id = state.get("open_reminder_id")
    if not reminder_id:
        return None
    reminder = await _deps(runtime).reminders.get(str(reminder_id))
    return reminder.appointment_id if reminder is not None else None


@traced("canned_reply")
async def canned_reply(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Deterministic templates for medical, injection, off-topic and abuse paths."""
    results = state.get("guardrail", {}).get("results", [])
    codes = {str(result.get("code")) for result in results if isinstance(result, dict)}
    if GuardrailCode.MEDICAL.value in codes:
        reply, intent = MSG.medical, "medical"
    elif GuardrailCode.INJECTION.value in codes:
        reply, intent = MSG.injection_refusal, "other"
    elif GuardrailCode.OFF_TOPIC.value in codes:
        reply, intent = MSG.off_topic, "other"
    elif GuardrailCode.ABUSE.value in codes:
        reply, intent = MSG.abuse_calm, "other"
    else:
        reply, intent = MSG.unknown_request, "other"
    del runtime
    return {"reply": reply, "intent": intent, "events": [{"type": "reply", "intent": intent}]}


def _intent_for_tools(calls: list[RawToolCall], current: str | None) -> str | None:
    for call in calls:
        mapped = _TOOL_INTENTS.get(call.name)
        if mapped is not None:
            return mapped
    return current


@traced("agent")
async def agent(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Render the prompt, call the chat model and append its message."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    verification = _verification(state)
    prompt = render_system_prompt(
        deps.facts,
        now_local=now.astimezone(deps.facts.tz),
        verification_status=verification.status.value,
        summary=str(state.get("summary") or ""),
    )
    history = list(state.get("messages", []))[-_MAX_MESSAGES:]
    messages: list[AnyMessage] = [SystemMessage(content=prompt), *history]
    model = deps.chat_model.chat_model("agent")
    bound = model.bind_tools(llm_tool_schemas()).bind(
        conversation_id=state.get("conversation_id", "")
    )
    try:
        response = await bound.ainvoke(messages)
    except ModelUnavailable as error:
        await deps.audit.append(
            AuditEvent(
                ts=now,
                actor_type="agent",
                actor_id="agent",
                event="guardrail.off_topic",
                conversation_id=state.get("conversation_id"),
                details=_redact({"model_error": error.detail}),
            )
        )
        return {
            "messages": [AIMessage(content=MSG.model_fallback, id=new_id("msg", now, _ID_RNG))],
            "reply": MSG.model_fallback,
            "intent": "other",
            "unresolved_streak": int(state.get("unresolved_streak") or 0) + 1,
        }
    usage: Mapping[str, Any] = response.usage_metadata or {}
    runtime.context.trace.record_model(
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
    )
    raw_calls = [
        RawToolCall(name=str(call["name"]), args=dict(call["args"]), call_id=str(call["id"]))
        for call in response.tool_calls
    ]
    iterations = int(state.get("iterations") or 0) + 1
    if raw_calls and iterations >= deps.settings.agent_max_iterations:
        response = AIMessage(
            content=str(response.content or "") or MSG.clarify_fallback,
            id=new_id("msg", now, _ID_RNG),
        )
    return {
        "messages": [response],
        "iterations": iterations,
        "intent": _intent_for_tools(raw_calls, state.get("intent")),
    }


@traced("tool_gate")
async def tool_gate(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """The only node that executes tools: authorize, execute, audit, emit ToolMessage."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    ctx = _tool_context(state, runtime)
    runner = GateRunner(deps.executor)
    forced = list(state.get("forced_tool_calls") or [])
    messages: list[AnyMessage] = []
    if forced:
        raw_calls = [
            RawToolCall(
                name=str(item["name"]),
                args=dict(item.get("args") or {}),
                call_id=str(item.get("id") or ""),
            )
            for item in forced
        ]
        messages.append(
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": raw.name,
                        "args": dict(raw.args),
                        "id": raw.call_id,
                        "type": "tool_call",
                    }
                    for raw in raw_calls
                ],
                id=new_id("msg", now, _ID_RNG),
            )
        )
        origin: str = "system"
    else:
        last = _last_ai_message(list(state.get("messages", [])))
        if last is None or not last.tool_calls:
            return {}
        raw_calls = [
            RawToolCall(name=str(call["name"]), args=dict(call["args"]), call_id=str(call["id"]))
            for call in last.tool_calls
        ]
        origin = "llm"

    merged: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    approval_payload: dict[str, Any] | None = None
    for raw in raw_calls:
        call_started = time.perf_counter()
        outcome = await runner.run(raw, ctx, origin=cast("Any", origin))
        call_duration = (time.perf_counter() - call_started) * 1000
        runtime.context.trace.add_policy(
            tool=raw.name,
            decision=outcome.decision,
            code=outcome.code,
            rule=outcome.rule,
        )
        runtime.context.trace.add_step(
            "tool_gate",
            duration_ms=call_duration,
            summary=f"{raw.name}: {outcome.decision}",
            data={
                "tool": raw.name,
                "decision": outcome.decision,
                "rule": outcome.rule,
                "code": outcome.code,
            },
        )
        events.append(
            {
                "type": "tool_call",
                "tool": raw.name,
                "decision": outcome.decision,
                "rule": outcome.rule,
                "code": outcome.code,
                "args": _redact(dict(raw.args)),
                "duration_ms": round(call_duration, 3),
            }
        )
        if outcome.decision == "approval":
            approval_payload = await _create_approval(state, runtime, raw, outcome)
            break
        messages.append(
            ToolMessage(
                content=json.dumps(outcome.tool_message, ensure_ascii=False, sort_keys=True),
                name=raw.name,
                tool_call_id=raw.call_id,
            )
        )
        _merge_state_updates(raw.name, outcome.state_updates, merged)
        retrieval = merged.get("retrieval")
        if isinstance(retrieval, dict) and raw.name == "search_knowledge":
            confidence = float(retrieval.get("confidence") or 0.0)
            if confidence < deps.settings.rag_min_confidence:
                merged["unresolved_streak"] = (
                    int(merged.get("unresolved_streak") or state.get("unresolved_streak") or 0) + 1
                )
        intent = _TOOL_INTENTS.get(raw.name)
        if intent is not None:
            merged["intent"] = intent

    pending = state.get("pending_intent")
    if isinstance(pending, dict) and pending.get("action") == "cancel" and approval_payload is None:
        replayed = await _replay_pending_cancel(
            state,
            runtime,
            pending,
            merged,
            messages,
            events,
        )
        if replayed is not None:
            approval_payload, messages, events, merged = replayed

    updates: dict[str, Any] = {"messages": messages, "events": events, **merged}
    if approval_payload is not None:
        updates["approval"] = approval_payload
    return updates


async def _replay_pending_cancel(  # noqa: PLR0913, PLR0917 - mirrors the gate bookkeeping
    state: ConversationState,
    runtime: Runtime[RunContext],
    pending: Mapping[str, Any],
    merged: dict[str, Any],
    messages: list[AnyMessage],
    events: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, list[AnyMessage], list[dict[str, Any]], dict[str, Any]] | None:
    """Replay a stored cancel intent after a successful verification (D23)."""
    verification = verification_from_dict(merged.get("verification"))
    if verification.status is not VerificationStatus.VERIFIED:
        return None
    appointment_id = str(pending.get("appointment_id") or "")
    if not appointment_id:
        merged["pending_intent"] = None
        return None
    deps = _deps(runtime)
    now = _now(state, runtime)
    raw = RawToolCall(
        name="cancel_appointment",
        args={"appointment_id": appointment_id},
        call_id=new_id("call", now, _ID_RNG),
    )
    verification_value = merged.get("verification") or state.get("verification") or {}
    effective_state = cast("ConversationState", {**state, "verification": verification_value})
    ctx = _tool_context(effective_state, runtime)
    runner = GateRunner(deps.executor)
    call_started = time.perf_counter()
    outcome = await runner.run(raw, ctx, origin=cast("Any", "llm"))
    duration = (time.perf_counter() - call_started) * 1000
    runtime.context.trace.add_policy(
        tool=raw.name, decision=outcome.decision, code=outcome.code, rule=outcome.rule
    )
    runtime.context.trace.add_step(
        "tool_gate",
        duration_ms=duration,
        summary=f"{raw.name}: {outcome.decision}",
        data={"tool": raw.name, "decision": outcome.decision, "rule": outcome.rule},
    )
    events.append(
        {
            "type": "tool_call",
            "tool": raw.name,
            "decision": outcome.decision,
            "rule": outcome.rule,
            "code": outcome.code,
            "args": _redact(dict(raw.args)),
            "duration_ms": round(duration, 3),
        }
    )
    merged["pending_intent"] = None
    if outcome.decision == "approval":
        return (
            await _create_approval(effective_state, runtime, raw, outcome),
            messages,
            events,
            merged,
        )
    messages.append(
        ToolMessage(
            content=json.dumps(outcome.tool_message, ensure_ascii=False, sort_keys=True),
            name=raw.name,
            tool_call_id=raw.call_id,
        )
    )
    return None, messages, events, merged


def _merge_state_updates(tool: str, updates: Mapping[str, Any], merged: dict[str, Any]) -> None:
    """Apply the gate's state-update whitelist (only identity tools write identity)."""
    for key, value in updates.items():
        if key not in _ALLOWED_STATE_UPDATES:
            continue
        if key in {"verification", "registration"} and tool not in _IDENTITY_WRITERS:
            continue
        merged[key] = value


async def _create_approval(
    state: ConversationState,
    runtime: Runtime[RunContext],
    raw: RawToolCall,
    outcome: Any,
) -> dict[str, Any]:
    deps = _deps(runtime)
    now = _now(state, runtime)
    expires_at = now + timedelta(minutes=deps.settings.approval_ttl_minutes)
    approval = Approval(
        id=new_id("apr", now, _ID_RNG),
        conversation_id=state.get("conversation_id", ""),
        tool_call_id=raw.call_id,
        tool=raw.name,
        args=cast("dict[str, Any]", _redact(dict(raw.args))),
        risk=str(outcome.risk),
        rule=str(outcome.rule),
        description=str(outcome.description),
        patient_id=_effective_patient_id(_tool_context(state, runtime)),
        status="pending",
        requested_at=now,
        expires_at=expires_at,
    )
    created, _ = await deps.approvals.create_idempotent(approval)
    await deps.audit.append(
        AuditEvent(
            ts=now,
            actor_type="agent",
            actor_id="agent",
            event="approval.requested",
            conversation_id=state.get("conversation_id"),
            target=created.id,
            details=_redact({"tool": raw.name, "rule": approval.rule, "risk": approval.risk}),
        )
    )
    return {
        "approval_id": created.id,
        "tool": raw.name,
        "args": dict(created.args),
        "rule": created.rule,
        "risk": created.risk,
        "description": created.description,
        "tool_call_id": created.tool_call_id,
        "expires_at": expires_at.isoformat(),
        "origin": "system" if state.get("forced_tool_calls") else "llm",
    }


@traced("approval_gate")
async def approval_gate(
    state: ConversationState, *, runtime: Runtime[RunContext]
) -> dict[str, Any]:
    """Stop with ``interrupt()``, then execute or reject the resumed decision."""
    payload = state.get("approval") or {}
    resume = interrupt(dict(payload))
    deps = _deps(runtime)
    now = _now(state, runtime)
    decision = resume if isinstance(resume, dict) else {}
    approval_id = str(payload.get("approval_id") or "")
    row = await deps.approvals.get(approval_id) if approval_id else None
    if row is None:
        return {"approval": None, "reply": MSG.approval_denied, "intent": "approval"}
    decided_by = str(decision.get("decided_by") or "reception")
    reason = decision.get("reason")
    expired = bool(decision.get("expired"))
    approved = bool(decision.get("approved")) and not expired
    status = "approved" if approved else ("expired" if expired else "rejected")
    await deps.approvals.decide(
        row.id,
        status=status,
        reason=str(reason) if reason else None,
        decided_by=decided_by,
        at=now,
    )
    await deps.audit.append(
        AuditEvent(
            ts=now,
            actor_type="operator",
            actor_id=decided_by,
            event=f"approval.{status}",
            conversation_id=state.get("conversation_id"),
            target=row.id,
            details=_redact({"reason": reason}),
        )
    )
    if not approved:
        approval_event = {"type": "approval", "tool": row.tool, "decision": status}
        if expired:
            ticket = await deps.handoff_service.create_ticket(
                conversation_id=state.get("conversation_id", ""),
                reason="approval_expired",
                now=now,
                messages=_recent_message_texts(state),
                patient_facts=await _patient_facts(state, runtime),
            )
            await deps.audit.append(
                AuditEvent(
                    ts=now,
                    actor_type="agent",
                    actor_id="agent",
                    event="handoff.created",
                    conversation_id=state.get("conversation_id"),
                    target=ticket.id,
                    details={"reason": "approval_expired"},
                )
            )
            return {
                "approval": None,
                "reply": MSG.approval_expired,
                "intent": "approval",
                "handoff": {
                    "reason": "approval_expired",
                    "ticket_id": ticket.id,
                    "priority": "normal",
                },
                "events": [approval_event],
            }
        return {
            "approval": None,
            "reply": MSG.approval_rejected,
            "intent": "approval",
            "events": [approval_event],
        }

    ctx = _tool_context(state, runtime)
    runner = GateRunner(deps.executor)
    raw = RawToolCall(name=row.tool, args=dict(row.args), call_id=row.tool_call_id)
    approved_rules = frozenset({ApprovalRule(row.rule)}) if row.rule else frozenset()
    started = time.perf_counter()
    outcome = await runner.run(
        raw,
        ctx,
        origin=cast("Any", payload.get("origin") or "llm"),
        approved_rules=approved_rules,
    )
    runtime.context.trace.add_policy(
        tool=raw.name, decision=outcome.decision, code=outcome.code, rule=outcome.rule
    )
    runtime.context.trace.add_step(
        "approval_gate",
        duration_ms=(time.perf_counter() - started) * 1000,
        summary=f"{raw.name}: {outcome.decision}",
        data={
            "tool": raw.name,
            "decision": outcome.decision,
            "rule": outcome.rule,
            "code": outcome.code,
            "approval": status,
        },
    )
    if outcome.decision != "allow":
        return {
            "approval": None,
            "reply": MSG.approval_denied,
            "intent": "approval",
            "messages": [
                ToolMessage(
                    content=json.dumps(outcome.tool_message, ensure_ascii=False),
                    name=raw.name,
                    tool_call_id=raw.call_id,
                )
            ],
        }
    updates: dict[str, Any] = {
        "approval": None,
        "messages": [
            ToolMessage(
                content=json.dumps(outcome.tool_message, ensure_ascii=False, sort_keys=True),
                name=raw.name,
                tool_call_id=raw.call_id,
            )
        ],
        "events": [{"type": "approval", "tool": raw.name, "decision": status}],
        **outcome.state_updates,
    }
    return updates


@traced("compose_reply")
async def compose_reply(
    state: ConversationState, *, runtime: Runtime[RunContext]
) -> dict[str, Any]:
    """Deterministic patient copy for forced-tool outcomes."""
    handoff = state.get("handoff") or {}
    forced = {
        str(call.get("name"))
        for call in state.get("forced_tool_calls") or []
        if isinstance(call, dict)
    }
    if handoff.get("priority") == "urgent":
        reply = MSG.emergency
    elif handoff.get("reason") == "approval_expired" and state.get("reply"):
        reply = str(state["reply"])
    elif handoff:
        reply = MSG.handoff_confirmation
    elif "cancel_appointment" in forced:
        payload = _last_tool_payload(state, "cancel_appointment")
        if payload.get("cancelled"):
            reply = MSG.cancel_confirmation.format(
                date_time=str(payload.get("date_time") or ""),
                branch=str(payload.get("branch") or ""),
                cancellation_policy=_deps(runtime).facts.policies["cancellation"],
            )
        else:
            reply = MSG.approval_denied
    elif "confirm_appointment" in forced or state.get("forced_tool_calls"):
        reply = MSG.confirm_done
    else:
        reply = state.get("reply") or MSG.unknown_request
    return {"reply": reply, "events": [{"type": "policy", "decision": "forced_reply"}]}


def _last_tool_payload(state: ConversationState, tool: str) -> dict[str, Any]:
    for message in reversed(list(state.get("messages", []))):
        if not isinstance(message, ToolMessage) or message.name != tool:
            continue
        try:
            payload = json.loads(str(message.content))
        except (TypeError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}
    return {}


def _style(reply: str, intent: str | None) -> str:
    """Apply the two deterministic style rules owned by the graph (S3)."""
    stripped = reply.strip()
    if intent in _SENSITIVE_INTENTS:
        return _EMOJI_RE.sub("", stripped).strip()
    matches = _EMOJI_RE.findall(stripped)
    if len(matches) <= 1:
        return stripped
    first = matches[0]
    parts = _EMOJI_RE.split(stripped)
    rebuilt = parts[0]
    for index, part in enumerate(parts[1:]):
        rebuilt += (first if index == 0 else "") + part
    return rebuilt.strip()


@traced("output_guard")
async def output_guard(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Filter every outgoing message and apply the emoji rules (S23/S3)."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    reply = state.get("reply")
    if not reply:
        last = _last_ai_message(list(state.get("messages", [])))
        reply = _message_text(last) if last is not None else MSG.clarify_fallback
    reply = _style(str(reply), state.get("intent"))
    risk = int(state.get("risk_score") or 0)
    events: list[dict[str, Any]] = []
    output_filter = deps.output_filter
    if output_filter is not None:
        verdict = _check_output(output_filter, reply, state, now)
        if not verdict.allowed:
            await deps.audit.append(
                AuditEvent(
                    ts=now,
                    actor_type="agent",
                    actor_id="agent",
                    event="policy.blocked_output",
                    conversation_id=state.get("conversation_id"),
                    details={"reasons": list(verdict.reasons)},
                )
            )
            reply = SAFE_FALLBACK
            risk = add_risk(risk, RiskEvent.BLOCKED_OUTPUT)
            events.append({"type": "policy", "decision": "blocked_output"})
    return {"reply": reply, "risk_score": risk, "events": events}


def _check_output(
    output_filter: OutputFilter,
    reply: str,
    state: ConversationState,
    now: datetime,
) -> Any:
    verification = _verification(state)
    user_typed = tuple(
        _message_text(message)
        for message in state.get("messages", [])[-20:]
        if isinstance(message, HumanMessage)
    )
    del now
    owner = verification.patient_id if verification.status is VerificationStatus.VERIFIED else None
    guardian_linked = owner if verification.acting_as is ActingAs.GUARDIAN else None
    context = OutputContext(
        verified_patient_id=owner,
        guardian_linked_patient_id=guardian_linked,
        recipient_patient_id=owner,
        user_typed_values=frozenset(user_typed),
    )
    return output_filter.check(reply, context)


@traced("escalation")
async def escalation(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Create a handoff ticket for risk or repeated unresolved turns (S11)."""
    if state.get("handoff"):
        return {}
    deps = _deps(runtime)
    now = _now(state, runtime)
    risk = int(state.get("risk_score") or 0)
    unresolved = int(state.get("unresolved_streak") or 0)
    if risk < _HANDOFF_RISK and unresolved < _UNRESOLVED_LIMIT:
        return {}
    reason = "risk" if risk >= _HANDOFF_RISK else "unresolved"
    ticket = await deps.handoff_service.create_ticket(
        conversation_id=state.get("conversation_id", ""),
        reason=reason,
        now=now,
        messages=_recent_message_texts(state),
        patient_facts=await _patient_facts(state, runtime),
    )
    await deps.audit.append(
        AuditEvent(
            ts=now,
            actor_type="agent",
            actor_id="agent",
            event="handoff.created",
            conversation_id=state.get("conversation_id"),
            target=ticket.id,
            details={"reason": reason},
        )
    )
    return {
        "handoff": {"reason": reason, "ticket_id": ticket.id, "priority": "normal"},
        "reply": state.get("reply") or MSG.handoff_unresolved,
        "events": [{"type": "handoff", "reason": reason, "ticket_id": ticket.id}],
    }


@traced("finish")
async def finish(state: ConversationState, *, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Add the first-contact notice, trim memory and commit the final reply."""
    deps = _deps(runtime)
    now = _now(state, runtime)
    reply = str(state.get("reply") or "").strip()
    messages = list(state.get("messages", []))
    if not reply:
        last = _last_ai_message(messages)
        reply = _message_text(last) if last is not None else MSG.clarify_fallback
        reply = _style(reply, state.get("intent"))
    updates: dict[str, Any] = {}
    if not state.get("notice_sent") and reply:
        reply = f"{MSG.first_contact_notice}\n\n{reply}"
        if "?" not in reply:
            reply = f"{reply}\n\n{MSG.follow_up_question}"
        updates["notice_sent"] = True
    remove: list[Any] = []
    if len(messages) > _MAX_MESSAGES:
        cutoff = len(messages) - _KEEP_MESSAGES
        remove = [
            RemoveMessage(id=str(message.id))
            for message in messages[:cutoff]
            if getattr(message, "id", None)
        ]
        updates["summary"] = _summarize(state)
    tail = messages[-1] if messages else None
    appended: list[Any] = []
    if not (
        isinstance(tail, AIMessage) and not tail.tool_calls and _message_text(tail).strip() == reply
    ):
        appended = [AIMessage(content=reply, id=new_id("msg", now, _ID_RNG))]
    updates.update(
        {
            "messages": [*remove, *appended],
            "reply": reply,
            "events": [{"type": "message", "reply": reply}],
        }
    )
    del deps
    return updates


def _summarize(state: ConversationState) -> str:
    events = state.get("events", [])
    tools = sorted(
        {
            str(event["tool"])
            for event in events
            if event.get("type") == "tool_call" and event.get("tool")
        }
    )
    previous = state.get("summary") or ""
    prefix = f"{previous} " if previous else ""
    tool_text = ", ".join(tools) if tools else "ninguna"
    return (
        f"{prefix}Resumen automático: intención {state.get('intent') or 'otra'}; "
        f"herramientas usadas: {tool_text}; sin datos personales."
    ).strip()
