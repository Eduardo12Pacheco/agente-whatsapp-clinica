import { Link } from "react-router";

import { Badge } from "@/components/Badge";
import { ShortId } from "@/components/ShortId";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatDayTime, formatDuration, formatNumber } from "@/lib/format";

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
          <div
            className={cn(
              "flex min-h-[72px] flex-col gap-1 border-b border-[var(--border)] px-4 py-3 hover:bg-[var(--surface-2)]",
              selectedRunId === trace.run_id && "bg-[var(--accent-soft)]",
            )}
          >
            <Link
              to={`/trazas/${trace.run_id}`}
              data-testid="trace-run-link"
              aria-current={selectedRunId === trace.run_id ? "page" : undefined}
              className="flex items-center justify-between gap-2 rounded-[var(--radius-input)]"
            >
              <span className="type-small font-medium text-text">
                {formatDayTime(trace.started_at)}
              </span>
              <Badge tone={trace.status === "ok" ? "success" : "danger"}>
                {trace.status === "ok" ? t("traces.status.ok") : t("traces.status.error")}
              </Badge>
            </Link>
            <div className="flex min-w-0 items-center justify-between gap-2">
              <ShortId value={trace.conversation_id} />
              <div
                className={cn(
                  "flex shrink-0 items-center gap-2 type-caption",
                  selectedRunId === trace.run_id ? "text-text-muted" : "text-text-subtle",
                )}
              >
                <span className="tabular">{formatDuration(trace.duration_ms)}</span>
                <span className="tabular">
                  {t("traces.chip.tokens", {
                    count: formatNumber((trace.input_tokens ?? 0) + (trace.output_tokens ?? 0)),
                  })}
                </span>
              </div>
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
