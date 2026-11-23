import { Badge } from "@/components/Badge";
import { Card, CardHeader } from "@/components/Card";
import { TraceTimeline, type TraceStep } from "@/components/TraceTimeline";
import { t } from "@/i18n/es-EC";
import { formatNumber } from "@/lib/format";

import type { TraceRecord } from "./queries";

function toTimelineSteps(trace: TraceRecord): TraceStep[] {
  return (trace.steps ?? []).map((step) => ({
    node: step.node,
    status: step.status === "error" ? "error" : "ok",
    durationMs: Math.max(0, Math.round(step.duration_ms ?? 0)),
    summary: step.summary || undefined,
    data: step.data,
  }));
}

function decisionTone(decision: string): "success" | "danger" | "warning" {
  if (decision === "deny") return "danger";
  if (decision === "approval") return "warning";
  return "success";
}

/** Trace header chips, timeline and redacted policy decisions (S65). */
export function RunDetail({ trace }: { trace: TraceRecord }) {
  const steps = toTimelineSteps(trace);
  const decisions = trace.policy?.decisions ?? [];
  const tokens = (trace.input_tokens ?? 0) + (trace.output_tokens ?? 0);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">{t("traces.chip.model", { model: trace.model })}</Badge>
        <Badge tone="neutral">
          {t("traces.chip.tokens", { count: formatNumber(tokens) })}
        </Badge>
        <Badge tone="neutral">
          {t("traces.chip.duration", { ms: trace.duration_ms })}
        </Badge>
        <Badge tone="neutral">{t("traces.chip.nodes", { count: steps.length })}</Badge>
      </div>

      <Card padding="lg">
        <CardHeader title={t("traces.steps")} />
        <TraceTimeline steps={steps} />
      </Card>

      <Card padding="lg">
        <CardHeader title={t("traces.policy")} />
        {decisions.length === 0 ? (
          <p className="type-small text-text-muted">{t("traces.policyEmpty")}</p>
        ) : (
          <div className="flex flex-col gap-2">
            {decisions.map((decision, index) => (
              <div
                key={`${decision.tool}-${index}`}
                className="flex flex-wrap items-center gap-2 border-b border-[var(--border)] pb-2 last:border-0 last:pb-0"
              >
                <span className="type-mono type-small text-text">{decision.tool}</span>
                <Badge tone={decisionTone(decision.decision)}>{decision.decision}</Badge>
                {decision.rule ? (
                  <span className="type-caption text-text-muted">
                    {t("traces.policyRule")}: {decision.rule}
                  </span>
                ) : null}
                {decision.code ? (
                  <span className="type-caption text-text-muted">{decision.code}</span>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </Card>

      <span className="sr-only">{t("traces.detail")}</span>
    </div>
  );
}
