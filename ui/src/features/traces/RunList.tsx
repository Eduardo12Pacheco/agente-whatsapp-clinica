import { Link } from "react-router";

import { Badge } from "@/components/Badge";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatDayTime, formatNumber } from "@/lib/format";

import type { TraceRecord } from "./queries";

/** One 72 px row of the trace list; selected rows use the accent-soft tone. */
export function RunList({
  items,
  selectedRunId,
}: {
  items: TraceRecord[];
  selectedRunId?: string;
}) {
  return (
    <ul aria-label={t("traces.listTitle")}>
      {items.map((trace) => (
        <li key={trace.id}>
          <Link
            to={`/trazas/${trace.run_id}`}
            aria-current={selectedRunId === trace.run_id ? "page" : undefined}
            className={cn(
              "flex min-h-[72px] flex-col gap-1 border-b border-[var(--border)] px-4 py-3 hover:bg-[var(--surface-2)]",
              selectedRunId === trace.run_id && "bg-[var(--accent-soft)]",
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="type-small font-medium text-text">
                {formatDayTime(trace.started_at)}
              </span>
              <Badge tone={trace.status === "ok" ? "success" : "danger"}>
                {trace.status === "ok" ? t("traces.status.ok") : t("traces.status.error")}
              </Badge>
            </div>
            <span className="truncate type-caption text-text-muted" title={trace.conversation_id}>
              {trace.conversation_id}
            </span>
            <div
              className={cn(
                "flex items-center justify-between gap-2 type-caption",
                selectedRunId === trace.run_id ? "text-text-muted" : "text-text-subtle",
              )}
            >
              <span className="tabular">
                {t("traces.chip.duration", { ms: trace.duration_ms })}
              </span>
              <span className="tabular">
                {t("traces.chip.tokens", {
                  count: formatNumber((trace.input_tokens ?? 0) + (trace.output_tokens ?? 0)),
                })}
              </span>
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}
