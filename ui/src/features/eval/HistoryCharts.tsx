import { useMemo } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardHeader } from "@/components/Card";
import { t } from "@/i18n/es-EC";
import { formatLatency, formatPercentValue } from "@/lib/format";

import { buildHistoryPoints, latencyAxisTick } from "./history";
import type { EvalReportSummary } from "./queries";

/** Two accessible history charts: success rate and p95 latency (S66). */
export function HistoryCharts({ reports }: { reports: EvalReportSummary[] }) {
  const points = useMemo(() => buildHistoryPoints(reports), [reports]);
  if (points.length === 0) return null;

  return (
    <Card padding="lg">
      <CardHeader title={t("eval.history.title")} />
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <h4 className="type-label mb-2 text-text-subtle">{t("eval.history.success")}</h4>
          <ResponsiveContainer width="100%" height={180}>
            <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                interval={0}
                tick={{ fontSize: 10 }}
                height={28}
                stroke="var(--text-subtle)"
              />
              <YAxis
                domain={[0, 100]}
                tick={{ fontSize: 11 }}
                stroke="var(--text-subtle)"
                tickFormatter={(value: number) => formatPercentValue(value)}
              />
              <Tooltip
                formatter={(value) => formatPercentValue(Number(value))}
                contentStyle={{
                  background: "var(--surface)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Line
                type="monotone"
                dataKey="success"
                stroke="var(--accent)"
                strokeWidth={2}
                dot={{ r: 3 }}
                name={t("eval.history.success")}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div>
          <h4 className="type-label mb-2 text-text-subtle">{t("eval.history.p95")}</h4>
          <ResponsiveContainer width="100%" height={180}>
            <LineChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                interval={0}
                tick={{ fontSize: 10 }}
                height={28}
                stroke="var(--text-subtle)"
              />
              <YAxis
                width={64}
                tick={{ fontSize: 11 }}
                stroke="var(--text-subtle)"
                tickFormatter={latencyAxisTick}
              />
              <Tooltip
                formatter={(value) => formatLatency(Number(value))}
                contentStyle={{
                  background: "var(--surface)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Line
                type="monotone"
                dataKey="p95"
                stroke="var(--info)"
                strokeWidth={2}
                dot={{ r: 3 }}
                name={t("eval.history.p95")}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
      <details className="mt-3">
        <summary className="cursor-pointer type-small text-[var(--accent)]">
          {t("eval.history.table")}
        </summary>
        <table className="mt-2 w-full border-collapse text-left">
          <thead>
            <tr>
              <th className="type-label px-2 py-1 text-text-subtle">{t("eval.history.date")}</th>
              <th className="type-label px-2 py-1 text-text-subtle">{t("eval.history.success")}</th>
              <th className="type-label px-2 py-1 text-text-subtle">{t("eval.history.p95")}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.label} className="border-t border-[var(--border)]">
                <td className="px-2 py-1 type-small text-text">{point.label}</td>
                <td className="px-2 py-1 type-small tabular text-text">
                  {formatPercentValue(point.success)}
                </td>
                <td className="px-2 py-1 type-small tabular text-text">
                  {formatLatency(point.p95)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </Card>
  );
}
