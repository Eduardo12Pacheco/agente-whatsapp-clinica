import { describe, expect, it } from "vitest";

import {
  approvalRuleLabel,
  guardrailLabel,
  intentLabel,
  nodeLabel,
  policyDecisionLabel,
  toolDecisionLabel,
  toolLabel,
  traceStepDetail,
} from "./labels";
import { asTurnDecision, guardBlocked, traceStepHref } from "./decisions";

const decision = {
  run_id: "run_01",
  turn_id: "turn_01",
  intent: "cancel",
  intent_confidence: 1,
  guardrail: { route: "agent", guardrails: [] },
  verification: { status: "verified" },
  tools: [
    {
      tool: "cancel_appointment",
      decision: "approval",
      rule: "cancel_lt_24h",
      code: "cancel_lt_24h",
      step: 4,
    },
  ],
  steps: { guard: 1, intent: 2, identity: 3, output: 7 },
  risk_score: 0,
  blocked: false,
};

describe("decision labels", () => {
  it("maps tool, rule, intent and node codes to Spanish labels", () => {
    expect(toolLabel("cancel_appointment")).toBe("Cancelar cita");
    expect(toolLabel("not_a_tool")).toBe("Herramienta");
    expect(approvalRuleLabel("cancel_lt_24h")).toBe("Cancelación con menos de 24 h");
    expect(intentLabel("cancel")).toBe("Cancelación");
    expect(nodeLabel("ingest")).toBe("Entrada del mensaje");
    expect(guardrailLabel("injection")).toBe("inyección");
    expect(toolDecisionLabel("approval")).toBe("aprobación");
    expect(policyDecisionLabel("deny")).toBe("Denegado");
  });

  it("flags only blocking guardrails", () => {
    expect(guardBlocked({ ...decision, guardrail: { route: "agent", guardrails: [] } } as never)).toBe(
      false,
    );
    expect(
      guardBlocked({ ...decision, guardrail: { route: "agent", guardrails: ["injection"] } } as never),
    ).toBe(true);
    expect(
      guardBlocked({ ...decision, guardrail: { route: "agent", guardrails: ["emergency"] } } as never),
    ).toBe(false);
  });

  it("links chips to the right trace step and rejects malformed metadata", () => {
    expect(traceStepHref(asTurnDecision(decision)!, 4)).toBe("/trazas/run_01#paso-4");
    expect(traceStepHref(asTurnDecision(decision)!, null)).toBeUndefined();
    expect(asTurnDecision({})).toBeNull();
    expect(asTurnDecision("nope")).toBeNull();
  });

  it("describes guard, model, tool and approval steps in Spanish", () => {
    expect(traceStepDetail({ node: "input_guard", status: "ok", data: { route: "agent", guardrails: [] } }).description).toBe(
      "Guard de entrada: sin alertas. Ruta: respuesta del agente.",
    );
    expect(
      traceStepDetail({
        node: "agent",
        status: "ok",
        data: { intent: "booking", tool_calls: ["find_available_slots"], model_error: false },
      }).description,
    ).toBe("Intención: Agendamiento. 1 herramienta propuesta.");
    const tool = traceStepDetail({
      node: "tool_gate",
      status: "ok",
      data: { tool: "cancel_appointment", decision: "approval", rule: "cancel_lt_24h", code: null },
    });
    expect(tool.description).toBe("Herramienta Cancelar cita: aprobación.");
    expect(tool.code).toContain("cancel_lt_24h");
    expect(
      traceStepDetail({
        node: "approval_gate",
        status: "ok",
        data: { decision: "rejected", tool: "cancel_appointment" },
      }).description,
    ).toBe("Aprobación rechazada.");
  });

  it("never renders the opaque English summary", () => {
    const detail = traceStepDetail({ node: "finish", status: "ok", data: { trimmed: true } });
    expect(detail.description).not.toContain("state fields updated");
    expect(detail.description).toBe("Respuesta enviada y memoria actualizada.");
  });
});
