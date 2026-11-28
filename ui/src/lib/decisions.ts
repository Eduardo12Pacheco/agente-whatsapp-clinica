import type { TraceStep } from "@/components/TraceTimeline";

export type ToolDecision = "allow" | "approval" | "deny";

export type TurnToolDecision = {
  tool: string;
  decision: string;
  rule: string | null;
  code: string | null;
  step: number | null;
};

export type TurnDecision = {
  run_id: string;
  turn_id: string | null;
  intent: string | null;
  intent_confidence: number | null;
  guardrail: { route: string; guardrails: string[] };
  verification: { status: string };
  tools: TurnToolDecision[];
  steps: {
    guard: number | null;
    intent: number | null;
    identity: number | null;
    output: number | null;
  };
  risk_score: number;
  blocked: boolean;
};

const BLOCKING_GUARDRAILS = new Set(["injection", "abuse", "off_topic"]);

export function guardBlocked(decision: TurnDecision): boolean {
  return decision.guardrail.guardrails.some((code) => BLOCKING_GUARDRAILS.has(code));
}

export function outputBlocked(decision: TurnDecision): boolean {
  return decision.blocked;
}

/** Deep link to one trace step (#paso-<index>), or undefined when absent. */
export function traceStepHref(
  decision: TurnDecision,
  step: number | null | undefined,
): string | undefined {
  if (!decision.run_id || step === null || step === undefined) return undefined;
  return `/trazas/${decision.run_id}#paso-${step}`;
}

/** Safe parse of the JSON object stored in a message meta field. */
export function asTurnDecision(value: unknown): TurnDecision | null {
  if (!value || typeof value !== "object") return null;
  const candidate = value as Partial<TurnDecision>;
  if (typeof candidate.run_id !== "string" || !candidate.steps) return null;
  if (typeof candidate.steps !== "object") return null;
  return {
    run_id: candidate.run_id,
    turn_id: typeof candidate.turn_id === "string" ? candidate.turn_id : null,
    intent: typeof candidate.intent === "string" ? candidate.intent : null,
    intent_confidence:
      typeof candidate.intent_confidence === "number" ? candidate.intent_confidence : null,
    guardrail: {
      route: candidate.guardrail?.route ?? "agent",
      guardrails: Array.isArray(candidate.guardrail?.guardrails)
        ? candidate.guardrail.guardrails.filter((item): item is string => typeof item === "string")
        : [],
    },
    verification: { status: candidate.verification?.status ?? "anonymous" },
    tools: Array.isArray(candidate.tools)
      ? candidate.tools
          .filter((item): item is TurnToolDecision => Boolean(item) && typeof item === "object")
          .map((item) => ({
            tool: String(item.tool ?? ""),
            decision: String(item.decision ?? "deny"),
            rule: typeof item.rule === "string" ? item.rule : null,
            code: typeof item.code === "string" ? item.code : null,
            step: typeof item.step === "number" ? item.step : null,
          }))
      : [],
    steps: {
      guard: numberOrNull(candidate.steps?.guard),
      intent: numberOrNull(candidate.steps?.intent),
      identity: numberOrNull(candidate.steps?.identity),
      output: numberOrNull(candidate.steps?.output),
    },
    risk_score: typeof candidate.risk_score === "number" ? candidate.risk_score : 0,
    blocked: Boolean(candidate.blocked),
  };
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" ? value : null;
}

/** A trace step as rendered by the timeline, with optional structured data. */
export type TraceStepView = Pick<TraceStep, "node" | "status"> & { data?: unknown };

export function traceStepData(step: TraceStepView): Record<string, unknown> {
  if (!step.data || typeof step.data !== "object") return {};
  return step.data as Record<string, unknown>;
}
