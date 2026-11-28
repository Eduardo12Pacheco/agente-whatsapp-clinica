import { formatLatencyAxis, formatShortDateTime } from "@/lib/format";

import type { EvalReportSummary } from "./queries";

export type HistoryPoint = { label: string; success: number; p95: number };

/** Chart points ordered by report time, labelled with date and time (T31/WP-8). */
export function buildHistoryPoints(reports: EvalReportSummary[]): HistoryPoint[] {
  return [...reports]
    .filter((report): report is EvalReportSummary & { generated_at: string } =>
      Boolean(report.generated_at),
    )
    .sort((left, right) => Date.parse(left.generated_at) - Date.parse(right.generated_at))
    .map((report) => ({
      label: formatShortDateTime(report.generated_at),
      success: (report.metrics.task_success_rate ?? 0) * 100,
      p95: report.metrics.latency_p95_ms ?? 0,
    }));
}

/** The p95 axis always states its unit, never a bare number (T31/WP-8). */
export function latencyAxisTick(value: number): string {
  return formatLatencyAxis(value);
}
