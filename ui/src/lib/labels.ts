import { esEC, t, type I18nKey } from "@/i18n/es-EC";

import { traceStepData, type TraceStepView } from "./decisions";

const INTENTS = new Set([
  "faq",
  "booking",
  "reschedule",
  "cancel",
  "identity",
  "emergency",
  "medical",
  "handoff",
  "approval",
  "other",
]);

const TOOL_DECISIONS = new Set(["allow", "approval", "deny"]);

function hasKey(key: string): key is I18nKey {
  return Object.prototype.hasOwnProperty.call(esEC, key);
}

export function intentLabel(intent: string | null | undefined): string {
  const key = intent && INTENTS.has(intent) ? intent : "other";
  return t(`inbox.intent.${key}` as I18nKey);
}

export function toolLabel(tool: string | null | undefined): string {
  const name = tool ?? "";
  return hasKey(`tool.${name}`) ? t(`tool.${name}` as I18nKey) : t("tool.unknown");
}

export function approvalRuleLabel(rule: string | null | undefined): string {
  const code = rule ?? "";
  return hasKey(`rule.${code}`) ? t(`rule.${code}` as I18nKey) : t("rule.unknown");
}

/** Spanish label for a policy deny code (the machine code stays secondary). */
export function denyCodeLabel(code: string | null | undefined): string {
  const key = code ?? "";
  return hasKey(`deny.${key}`) ? t(`deny.${key}` as I18nKey) : t("deny.unknown");
}

export function toolDecisionLabel(decision: string | null | undefined): string {
  if (decision === "allow") return t("inbox.event.allow");
  if (decision === "approval") return t("inbox.event.approval");
  if (decision === "deny") return t("inbox.event.deny");
  return t("trace.policy.approval");
}

export function policyDecisionLabel(decision: string | null | undefined): string {
  if (decision === "allow") return t("trace.policy.allow");
  if (decision === "deny") return t("trace.policy.deny");
  if (decision === "approval") return t("trace.policy.approval");
  return t("trace.policy.approval");
}

/** Spanish label for an audit event key; the raw key stays as secondary mono. */
export function auditEventLabel(event: string | null | undefined): string {
  const key = event ?? "";
  return hasKey(`audit.event.${key}`)
    ? t(`audit.event.${key}` as I18nKey)
    : t("audit.event.unknown");
}

const FAKE_MODEL_IDS = new Set(["fake", "scripted", "free", "demo_booking", "demo_policy"]);

/** Human model label for traces: never expose the fake provider or its scripts. */
export function traceModelLabel(model: string | null | undefined): string {
  const name = (model ?? "").trim();
  if (!name) return t("topbar.modelUnavailable");
  const normalized = name.toLowerCase();
  if (FAKE_MODEL_IDS.has(normalized) || normalized.startsWith("fake")) {
    return t("topbar.modelDemo");
  }
  return t("traces.chip.model", { model: name });
}

type BranchOption = { code: string; name: string };
type ServiceOption = { code: string; name: string };
type PractitionerOption = { id: string; name: string };

/** Resolve a branch code to its catalogue name (null when the catalogue is absent). */
export function clinicBranchName(
  code: string | null | undefined,
  branches: readonly BranchOption[] | undefined,
): string | null {
  if (!code) return null;
  return branches?.find((branch) => branch.code === code)?.name ?? null;
}

/** Resolve a service code to its catalogue name. */
export function clinicServiceName(
  code: string | null | undefined,
  services: readonly ServiceOption[] | undefined,
): string | null {
  if (!code) return null;
  return services?.find((service) => service.code === code)?.name ?? null;
}

/** Resolve a practitioner id to the catalogue name. */
export function clinicPractitionerName(
  id: string | null | undefined,
  practitioners: readonly PractitionerOption[] | undefined,
): string | null {
  if (!id) return null;
  return practitioners?.find((practitioner) => practitioner.id === id)?.name ?? null;
}

export function guardrailLabel(code: string): string {
  return hasKey(`trace.guardrail.${code}`) ? t(`trace.guardrail.${code}` as I18nKey) : code;
}

export function nodeLabel(node: string): string {
  return hasKey(`trace.node.${node}`)
    ? t(`trace.node.${node}` as I18nKey)
    : t("trace.node.unknown");
}

function routeLabel(route: string): string {
  return hasKey(`trace.route.${route}`)
    ? t(`trace.route.${route}` as I18nKey)
    : t("trace.route.agent");
}

function sourceLabel(source: string): string {
  return hasKey(`trace.source.${source}`)
    ? t(`trace.source.${source}` as I18nKey)
    : t("trace.source.text");
}

function approvalDecisionLabel(decision: string): string {
  if (hasKey(`trace.decision.${decision}`)) {
    return t(`trace.decision.${decision}` as I18nKey);
  }
  return t("trace.decision.pending");
}

function toolList(names: string[]): string {
  if (names.length === 0) return t("trace.step.agentToolsNone");
  return names.map((name) => toolLabel(name)).join(", ");
}

/** Spanish title, description and secondary code for one trace step (T28). */
export function traceStepDetail(step: TraceStepView): {
  title: string;
  description: string;
  code?: string;
} {
  const data = traceStepData(step);
  const title = nodeLabel(step.node);
  switch (step.node) {
    case "ingest":
      return {
        title,
        description: t("trace.step.ingest", {
          source: sourceLabel(String(data["input_source"] ?? "text")),
        }),
      };
    case "input_guard": {
      const codes = Array.isArray(data["guardrails"]) ? data["guardrails"].map(String) : [];
      const detail =
        codes.length > 0
          ? codes.map((code) => guardrailLabel(code)).join(", ")
          : t("trace.step.input_guardClean");
      return {
        title,
        description: t("trace.step.input_guard", {
          detail,
          route: routeLabel(String(data["route"] ?? "agent")),
        }),
        code: codes.length > 0 ? codes.join(", ") : undefined,
      };
    }
    case "prepare_forced": {
      const names = Array.isArray(data["forced_tools"]) ? data["forced_tools"].map(String) : [];
      return {
        title,
        description: t("trace.step.prepare_forced", { tools: toolList(names) }),
        code: names.length > 0 ? names.join(", ") : undefined,
      };
    }
    case "canned_reply":
      return {
        title,
        description: t("trace.step.canned", { intent: intentLabel(String(data["intent"] ?? "")) }),
      };
    case "agent": {
      if (data["model_error"]) {
        return { title, description: t("trace.step.agentError") };
      }
      const names = Array.isArray(data["tool_calls"]) ? data["tool_calls"].map(String) : [];
      const tools =
        names.length === 0
          ? t("trace.step.agentToolsNone")
          : names.length === 1
            ? t("trace.step.agentToolsOne")
            : t("trace.step.agentToolsMany", { count: names.length });
      return {
        title,
        description: t("trace.step.agent", {
          intent: intentLabel(String(data["intent"] ?? "")),
          tools,
        }),
        code: names.length > 0 ? names.join(", ") : undefined,
      };
    }
    case "tool_gate": {
      const tool = typeof data["tool"] === "string" ? data["tool"] : null;
      const decision =
        typeof data["decision"] === "string" && TOOL_DECISIONS.has(data["decision"])
          ? data["decision"]
          : "deny";
      const rule = typeof data["rule"] === "string" ? data["rule"] : null;
      const code = typeof data["code"] === "string" ? data["code"] : undefined;
      return {
        title,
        description:
          tool !== null
            ? t("trace.step.tool", {
                label: toolLabel(tool),
                decision: toolDecisionLabel(decision),
              })
            : t("trace.step.unknown"),
        code: [tool, rule, code].filter(Boolean).join(" · ") || undefined,
      };
    }
    case "approval_gate": {
      const decision = typeof data["decision"] === "string" ? data["decision"] : "pending";
      return {
        title,
        description: t("trace.step.approval", { decision: approvalDecisionLabel(decision) }),
        code: typeof data["tool"] === "string" ? data["tool"] : undefined,
      };
    }
    case "compose_reply":
      return {
        title,
        description: t("trace.step.compose", {
          intent: intentLabel(String(data["intent"] ?? "")),
        }),
      };
    case "output_guard":
      return {
        title,
        description: t("trace.step.output", {
          detail: data["blocked"] ? t("decision.output.blocked") : t("decision.output.clean"),
        }),
      };
    case "escalation":
      return {
        title,
        description: data["handoff"]
          ? t("trace.step.escalation", { reason: String(data["reason"] ?? "") })
          : t("trace.step.escalationNone"),
      };
    case "finish":
      return {
        title,
        description: data["trimmed"] ? t("trace.step.finish") : t("trace.step.finishSimple"),
      };
    default:
      return { title, description: t("trace.step.unknown") };
  }
}
