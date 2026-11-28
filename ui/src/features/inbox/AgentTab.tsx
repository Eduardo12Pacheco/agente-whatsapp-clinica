import { Link } from "react-router";

import { Badge, RiskBadge, type RiskLevel } from "@/components/Badge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Activity, Bot } from "@/components/icons";
import { Skeleton } from "@/components/Skeleton";
import { t, type I18nKey } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatMetric, formatPercentValue } from "@/lib/format";
import { approvalRuleLabel, denyCodeLabel, policyDecisionLabel, toolLabel } from "@/lib/labels";

import { useAgentContext, type ConversationDetail } from "./queries";

const INTENTS = new Set([
  "faq",
  "booking",
  "reschedule",
  "cancel",
  "identity",
  "emergency",
  "medical",
  "handoff",
  "other",
]);

function intentLabel(intent: string | null): string {
  const key = intent && INTENTS.has(intent) ? intent : "other";
  return t(`inbox.intent.${key}` as I18nKey);
}

function decisionTone(decision: string): "success" | "danger" | "warning" {
  if (decision === "allow") return "success";
  if (decision === "approval") return "warning";
  return "danger";
}

function decisionLabel(decision: string): string {
  if (decision === "allow") return t("inbox.event.allow");
  if (decision === "approval") return t("inbox.event.approval");
  return t("inbox.event.deny");
}

function riskLevel(score: number): RiskLevel {
  if (score >= 60) return "high";
  if (score >= 30) return "medium";
  return "low";
}

function pretty(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

/** Agente tab: intent, retrieval, tool calls, policy decisions and the trace. */
export function AgentTab({
  conversation,
  enabled,
}: {
  conversation: ConversationDetail;
  enabled: boolean;
}) {
  const context = useAgentContext(conversation.id, enabled);
  if (context.isLoading) return <Skeleton lines={8} label={t("common.loading")} />;
  if (context.isError) {
    return <ErrorBanner onRetry={() => void context.refetch()} />;
  }
  const data = context.data;
  if (!data) return null;
  const confidence = Math.max(0, Math.min(100, (data.retrieval?.confidence ?? 0) * 100));
  const sources = data.retrieval?.sources ?? [];
  const empty = !data.intent && data.tool_calls.length === 0 && data.policy_decisions.length === 0;
  if (empty) {
    return (
      <p className="type-small text-text-muted" data-testid="agent-empty">
        {t("inbox.agent.empty")}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex flex-col gap-1">
          <span className="type-caption text-text-subtle">{t("inbox.agent.intent")}</span>
          <Badge tone="accent" icon={<Bot className="size-3" aria-hidden="true" />}>
            {intentLabel(data.intent)}
          </Badge>
        </div>
        <div className="flex flex-col items-end gap-1">
          <span className="type-caption text-text-subtle">{t("inbox.agent.risk")}</span>
          <RiskBadge risk={riskLevel(data.risk_score)} />
        </div>
      </div>

      <div className="flex flex-col gap-1">
        <div className="flex items-center justify-between type-caption text-text-subtle">
          <span>{t("inbox.agent.confidence")}</span>
          <span className="tabular">{formatPercentValue(confidence)}</span>
        </div>
        <div
          role="progressbar"
          aria-label={t("inbox.agent.confidence")}
          aria-valuenow={Math.round(confidence)}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-1.5 overflow-hidden rounded-full bg-[var(--surface-2)]"
        >
          <div
            className="h-full rounded-full bg-[var(--accent)]"
            style={{ width: `${Math.max(0, Math.min(100, confidence))}%` }}
          />
        </div>
      </div>

      <section className="flex flex-col gap-2">
        <h4 className="type-label text-text-subtle">{t("inbox.agent.sources")}</h4>
        {sources.length === 0 ? (
          <p className="type-small text-text-muted">{t("inbox.agent.noSources")}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {sources.map((source) => (
              <li key={`${source.doc_id}-${source.title}`} className="flex justify-between gap-2">
                <span className="truncate type-small text-text" title={source.title}>
                  {source.title}
                </span>
                <span className="shrink-0 tabular type-caption text-text-subtle">
                  {formatMetric(source.score)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-2">
        <h4 className="type-label text-text-subtle">{t("inbox.agent.toolCalls")}</h4>
        {data.tool_calls.length === 0 ? (
          <p className="type-small text-text-muted">{t("inbox.agent.empty")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {data.tool_calls.map((call, index) => (
              <li
                key={`${call.tool}-${index}`}
                className="rounded-[var(--radius-input)] border border-[var(--border)] p-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span title={call.tool} className="min-w-0 truncate type-caption text-text">
                    {toolLabel(call.tool)}{" "}
                    <span className="font-mono text-text-subtle">{call.tool}</span>
                  </span>
                  <Badge tone={decisionTone(call.decision)}>{decisionLabel(call.decision)}</Badge>
                </div>
                <div className="mt-1 flex flex-wrap gap-x-3 type-caption text-text-subtle">
                  {call.rule ? (
                    <span>
                      {t("inbox.event.rule", { rule: approvalRuleLabel(call.rule) })}{" "}
                      <span className="font-mono">{call.rule}</span>
                    </span>
                  ) : null}
                  {call.code ? <span>{t("inbox.event.code", { code: call.code })}</span> : null}
                  <span>{t("inbox.event.duration", { ms: Math.round(call.duration_ms) })}</span>
                </div>
                {Object.keys(call.args).length > 0 ? (
                  <details className="mt-1">
                    <summary className="cursor-pointer type-caption text-[var(--accent)]">
                      {t("inbox.event.args")}
                    </summary>
                    <pre className="mt-1 overflow-x-auto rounded bg-[var(--surface-2)] p-2 font-mono type-caption text-text">
                      {pretty(call.args)}
                    </pre>
                  </details>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-2">
        <h4 className="type-label text-text-subtle">{t("inbox.agent.policy")}</h4>
        {data.policy_decisions.length === 0 ? (
          <p className="type-small text-text-muted">{t("inbox.agent.empty")}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {data.policy_decisions.map((decision, index) => (
              <li
                key={`${decision.tool ?? "policy"}-${index}`}
                className={cn("flex items-center justify-between gap-2 type-caption")}
              >
                <span
                  title={decision.tool ?? t("inbox.event.policy")}
                  className="min-w-0 truncate text-text"
                >
                  {decision.tool ? `${toolLabel(decision.tool)} ` : `${t("inbox.event.policy")} `}
                  <span className="font-mono text-text-subtle">{decision.tool ?? ""}</span>
                </span>
                <span className="text-text-subtle">
                  {policyDecisionLabel(decision.decision)}
                  {decision.code ? (
                    <>
                      {" "}
                      <span className="font-mono type-caption">{denyCodeLabel(decision.code)}</span>
                    </>
                  ) : null}
                  {!decision.code && decision.rule ? (
                    <> {approvalRuleLabel(decision.rule)}</>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {data.last_run_id ? (
        <Link
          to={`/trazas/${data.last_run_id}`}
          className="inline-flex items-center gap-1.5 type-small text-[var(--accent)] hover:underline"
        >
          <Activity className="size-4" aria-hidden="true" />
          {t("inbox.agent.trace")}
        </Link>
      ) : null}
    </div>
  );
}
