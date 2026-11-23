import { Card } from "@/components/Card";
import { t } from "@/i18n/es-EC";
import { formatNumber } from "@/lib/format";

import type { EvalMetrics } from "./queries";

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <p className="type-label text-text-subtle">{label}</p>
      <p className="mt-1 tabular type-display text-text">{value}</p>
    </Card>
  );
}

/** Four KPI cards of the latest evaluation report (DESIGN §5.6). */
export function StatCards({ metrics }: { metrics: EvalMetrics | undefined }) {
  const success = Math.round((metrics?.task_success_rate ?? 0) * 100);
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label={t("eval.successRate")}
        value={t("eval.percent", { value: formatNumber(success) })}
      />
      <StatCard
        label={t("eval.leaks")}
        value={t("eval.count", { value: formatNumber(metrics?.leak_count ?? 0) })}
      />
      <StatCard
        label={t("eval.violations")}
        value={t("eval.count", {
          value: formatNumber(metrics?.policy_violation_count ?? 0),
        })}
      />
      <StatCard
        label={t("eval.p95")}
        value={t("eval.milliseconds", {
          value: formatNumber(Math.round(metrics?.latency_p95_ms ?? 0)),
        })}
      />
    </div>
  );
}
