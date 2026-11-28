import { Link } from "react-router";

import { Badge, type BadgeTone } from "./Badge";
import { CircleCheck, CircleX, Lock, ShieldCheck } from "./icons";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatPercent } from "@/lib/format";
import {
  guardBlocked,
  outputBlocked,
  traceStepHref,
  type TurnDecision,
  type TurnToolDecision,
} from "@/lib/decisions";
import {
  approvalRuleLabel,
  guardrailLabel,
  intentLabel,
  toolDecisionLabel,
  toolLabel,
} from "@/lib/labels";

function Chip({
  tone,
  href,
  title,
  children,
}: {
  tone: BadgeTone;
  href?: string;
  title: string;
  children: React.ReactNode;
}) {
  const badge = <Badge tone={tone}>{children}</Badge>;
  if (!href) {
    return (
      <span title={title} className="inline-flex">
        {badge}
      </span>
    );
  }
  return (
    <Link
      to={href}
      title={title}
      className="inline-flex rounded-[var(--radius-pill)] hover:brightness-95"
    >
      {badge}
    </Link>
  );
}

function Arrow() {
  return (
    <span aria-hidden="true" className="type-caption text-text-subtle">
      →
    </span>
  );
}

function toolTitle(tool: TurnToolDecision): string {
  return t("decision.tool.title", {
    tool: toolLabel(tool.tool),
    code: tool.tool,
    decision: toolDecisionLabel(tool.decision),
    rule: tool.rule ? `${approvalRuleLabel(tool.rule)} (${tool.rule})` : t("decision.tool.noRule"),
  });
}

/** Compact agent decision chain under an agent bubble (T28/DESIGN §9). */
export function DecisionRibbon({
  decision,
  className,
  testId = "decision-ribbon",
}: {
  decision: TurnDecision;
  className?: string;
  testId?: string;
}) {
  const blocked = guardBlocked(decision);
  const outputOff = outputBlocked(decision);
  const guardMark = blocked ? "✗" : "✓";
  const outputMark = outputOff ? "✗" : "✓";
  const deterministic =
    decision.guardrail.route === "forced" ||
    decision.guardrail.route === "canned" ||
    decision.guardrail.route === "emergency";
  const confidence =
    decision.intent_confidence === null
      ? `· ${deterministic ? t("decision.intent.rule") : t("decision.intent.noConfidence")}`
      : formatPercent(decision.intent_confidence);
  const guardDetail = blocked
    ? decision.guardrail.guardrails.map((code) => guardrailLabel(code)).join(", ")
    : t("decision.guard.clean");
  const identityLabel =
    decision.verification.status === "verified"
      ? t("decision.identity.verified")
      : decision.verification.status === "locked"
        ? t("decision.identity.locked")
        : t("decision.identity.pending");
  const identityTone: BadgeTone =
    decision.verification.status === "verified"
      ? "success"
      : decision.verification.status === "locked"
        ? "danger"
        : "neutral";
  const outputLabel = outputOff ? t("decision.output.fail") : t("decision.output.pass");
  const toolHref = (tool: TurnToolDecision) => traceStepHref(decision, tool.step);

  const compactTools =
    decision.tools.length === 0
      ? t("decision.compact.toolsNone")
      : decision.tools.length === 1
        ? t("decision.compact.toolsOne")
        : t("decision.compact.toolsMany", { count: decision.tools.length });

  return (
    <div
      data-testid={testId}
      role="group"
      aria-label={t("decision.label")}
      data-blocked={outputOff ? "true" : "false"}
      className={cn("@container flex flex-col gap-1", className)}
    >
      <div
        className="hidden flex-wrap items-center gap-1 @min-[640px]:flex"
        data-testid={`${testId}-full`}
      >
        <Chip
          tone={blocked ? "danger" : "success"}
          href={traceStepHref(decision, decision.steps.guard)}
          title={t("decision.guard.title", { detail: guardDetail })}
        >
          {blocked ? t("decision.guard.fail") : t("decision.guard.pass")}
        </Chip>
        <Arrow />
        <Chip
          tone="info"
          href={traceStepHref(decision, decision.steps.intent)}
          title={t("decision.intent.title", {
            label: intentLabel(decision.intent),
            confidence,
          })}
        >
          {t("decision.intent", { label: intentLabel(decision.intent) })}{" "}
          <span className="tabular text-text-muted">{confidence}</span>
        </Chip>
        <Arrow />
        <Chip
          tone={identityTone}
          href={traceStepHref(decision, decision.steps.identity)}
          title={t("decision.identity.title", { status: identityLabel })}
        >
          {decision.verification.status === "locked" ? (
            <Lock className="size-3" aria-hidden="true" />
          ) : (
            <ShieldCheck className="size-3" aria-hidden="true" />
          )}
          {identityLabel}
        </Chip>
        {decision.tools.map((tool, index) => (
          <span key={`${tool.tool}-${index}`} className="inline-flex items-center gap-1">
            <Arrow />
            <Chip
              tone={
                tool.decision === "approval"
                  ? "warning"
                  : tool.decision === "deny"
                    ? "danger"
                    : "success"
              }
              href={toolHref(tool)}
              title={toolTitle(tool)}
            >
              {t("decision.tool.withDecision", {
                label: toolLabel(tool.tool),
                decision: toolDecisionLabel(tool.decision),
              })}
            </Chip>
          </span>
        ))}
        <Arrow />
        <Chip
          tone={outputOff ? "danger" : "success"}
          href={traceStepHref(decision, decision.steps.output)}
          title={t("decision.output.title", {
            detail: outputOff ? t("decision.output.blocked") : t("decision.output.clean"),
          })}
        >
          {outputOff ? (
            <CircleX className="size-3" aria-hidden="true" />
          ) : (
            <CircleCheck className="size-3" aria-hidden="true" />
          )}
          {outputLabel}
        </Chip>
      </div>
      <div
        className="flex flex-wrap items-center gap-1 type-caption text-text-muted @min-[640px]:hidden"
        data-testid={`${testId}-compact`}
      >
        <Chip
          tone={blocked ? "danger" : "success"}
          href={traceStepHref(decision, decision.steps.guard)}
          title={t("decision.guard.title", { detail: guardDetail })}
        >
          {t("decision.compact.guard", { mark: guardMark })}
        </Chip>
        <span aria-hidden="true">·</span>
        <Chip
          tone="info"
          href={traceStepHref(decision, decision.steps.intent)}
          title={t("decision.intent.title", {
            label: intentLabel(decision.intent),
            confidence,
          })}
        >
          {t("decision.intent", { label: intentLabel(decision.intent) })}
        </Chip>
        <span aria-hidden="true">·</span>
        <Chip
          tone={identityTone}
          href={traceStepHref(decision, decision.steps.identity)}
          title={t("decision.identity.title", { status: identityLabel })}
        >
          {identityLabel}
        </Chip>
        <span aria-hidden="true">·</span>
        <Chip
          tone={decision.tools.length > 0 ? "accent" : "neutral"}
          href={traceStepHref(decision, decision.tools[0]?.step ?? null)}
          title={
            decision.tools.length > 0
              ? decision.tools.map((tool) => toolTitle(tool)).join(" · ")
              : compactTools
          }
        >
          {compactTools}
        </Chip>
        <span aria-hidden="true">·</span>
        <Chip
          tone={outputOff ? "danger" : "success"}
          href={traceStepHref(decision, decision.steps.output)}
          title={t("decision.output.title", {
            detail: outputOff ? t("decision.output.blocked") : t("decision.output.clean"),
          })}
        >
          {t("decision.compact.output", { mark: outputMark })}
        </Chip>
      </div>
    </div>
  );
}
