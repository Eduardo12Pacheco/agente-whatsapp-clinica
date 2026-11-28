import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { FlaskConical, Play } from "@/components/icons";
import { useReady } from "@/api/queries";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { useAuth } from "@/lib/auth";
import { formatDayTime } from "@/lib/format";

import { HistoryCharts } from "./HistoryCharts";
import { ScenarioDrawer } from "./ScenarioDrawer";
import { ScenarioTable } from "./ScenarioTable";
import { StatCards } from "./StatCards";
import {
  newestReport,
  useEvalReport,
  useEvalReports,
  useRunEval,
  type EvalProgress,
  type EvalScenarioResult,
} from "./queries";

type ResultFilter = "all" | "passed" | "failed";
type KindFilter = "all" | "adversarial" | "regular";

const RESULT_FILTERS: { value: ResultFilter; label: string }[] = [
  { value: "all", label: t("eval.filter.all") },
  { value: "passed", label: t("eval.filter.passed") },
  { value: "failed", label: t("eval.filter.failed") },
];

const KIND_FILTERS: { value: KindFilter; label: string }[] = [
  { value: "all", label: t("eval.filter.all") },
  { value: "adversarial", label: t("eval.filter.adversarial") },
  { value: "regular", label: t("eval.filter.regular") },
];

function FilterPills<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="type-caption text-text-subtle">{label}</span>
      <div className="flex flex-wrap gap-1" role="group" aria-label={label}>
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={value === option.value}
            onClick={() => onChange(option.value)}
            className={cn(
              "inline-flex h-7 items-center rounded-[var(--radius-pill)] px-2.5 type-caption transition-colors",
              value === option.value
                ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                : "bg-[var(--surface-2)] text-text-muted hover:text-text",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Evaluación: last-report KPIs, scenario table, history and a fake/current run (S66). */
export function EvalPage() {
  const { user } = useAuth();
  const ready = useReady();
  const [selectedReportId, setSelectedReportId] = useState<string | undefined>(undefined);
  const [selectedScenario, setSelectedScenario] = useState<EvalScenarioResult | null>(null);
  const [resultFilter, setResultFilter] = useState<ResultFilter>("all");
  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [running, setRunning] = useState(false);
  const [runId, setRunId] = useState<string | undefined>(undefined);
  const [progress, setProgress] = useState<EvalProgress | null>(null);

  const reports = useEvalReports({ poll: running, waitForId: runId });
  const latest = useMemo(() => newestReport(reports.data?.items), [reports.data]);
  const finished = Boolean(
    running && runId && reports.data?.items.some((item) => item.id === runId),
  );
  const activeRunning = running && !finished;
  const reportId = selectedReportId ?? (finished ? runId : undefined) ?? latest?.id;
  const report = useEvalReport(reportId);
  const runEval = useRunEval();
  const filteredScenarios = useMemo(() => {
    const scenarios = report.data?.scenarios ?? [];
    return scenarios.filter((scenario) => {
      if (resultFilter === "passed" && !scenario.passed) return false;
      if (resultFilter === "failed" && scenario.passed) return false;
      if (kindFilter === "adversarial" && !scenario.adversarial) return false;
      if (kindFilter === "regular" && scenario.adversarial) return false;
      return true;
    });
  }, [report.data, resultFilter, kindFilter]);

  useEffect(() => {
    if (!running || typeof EventSource === "undefined") return;
    const source = new EventSource("/api/v1/events", { withCredentials: true });
    const handler = (event: MessageEvent<string>) => {
      try {
        const payload = JSON.parse(event.data) as EvalProgress;
        if (runId && payload.run_id !== runId) return;
        setProgress(payload);
        if (payload.status === "completed" && payload.report_id) {
          setSelectedReportId(payload.report_id);
          setRunning(false);
        }
        if (payload.status === "failed") setRunning(false);
      } catch {
        // ignore malformed progress frames
      }
    };
    source.addEventListener("eval.progress", handler as EventListener);
    return () => source.close();
  }, [running, runId]);

  const roleAllowed = user?.role === "admin";
  const modelOffline = ready.data ? !ready.data.model.ok : false;
  const runDisabledReason = !roleAllowed
    ? t("eval.runDisabledRole")
    : modelOffline
      ? t("eval.runDisabledOffline")
      : null;

  const startRun = () => {
    const mode = ready.data?.model.provider === "fake" ? "fake" : "current";
    runEval.mutate(mode, {
      onSuccess: (data) => {
        setRunId(data.run_id);
        setProgress({ run_id: data.run_id, done: 0, total: 0 });
        setRunning(true);
      },
    });
  };

  const done = activeRunning ? (progress?.done ?? 0) : 0;
  const total = activeRunning ? (progress?.total ?? 0) : 0;
  const percent = total > 0 ? Math.round((done / total) * 100) : 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("pages.evaluacion.title")}</h1>
        <span title={runDisabledReason ?? undefined}>
          <Button
            variant="primary"
            size="sm"
            icon={<Play className="size-4" />}
            disabled={runDisabledReason !== null || running}
            onClick={startRun}
          >
            {running ? t("eval.running") : t("eval.run")}
          </Button>
        </span>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-6">
        {reports.isError ? (
          <ErrorBanner onRetry={() => void reports.refetch()} />
        ) : reports.isLoading ? (
          <div className="rounded-[var(--radius-card)] border border-[var(--border)] p-4">
            <Skeleton lines={8} label={t("eval.loading")} />
          </div>
        ) : latest === undefined ? (
          <EmptyState
            icon={FlaskConical}
            title={t("eval.emptyTitle")}
            description={t("eval.emptyBody")}
            action={
              <Button
                variant="primary"
                size="sm"
                disabled={runDisabledReason !== null}
                onClick={startRun}
              >
                {t("eval.run")}
              </Button>
            }
          />
        ) : (
          <>
            {activeRunning ? (
              <div className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2 type-caption text-text-muted">
                  <span>{t("eval.progressStarting")}</span>
                  <span className="tabular">
                    {total > 0 ? t("eval.progress", { done, total }) : null}
                  </span>
                </div>
                <div
                  role="progressbar"
                  aria-label={t("eval.progressLabel")}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={percent}
                  className="h-1.5 w-full overflow-hidden rounded bg-[var(--surface-2)]"
                >
                  <div
                    className="h-full rounded bg-[var(--accent)] transition-[width] duration-[var(--motion-panel)]"
                    style={{ width: `${Math.max(4, percent)}%` }}
                  />
                </div>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="type-caption text-text-subtle">
                {report.data?.generated_at ?? latest.generated_at
                  ? t("eval.lastReport", {
                      date: formatDayTime(
                        (report.data?.generated_at ?? latest.generated_at) as string,
                      ),
                    })
                  : latest.id}
              </p>
              <p className="type-caption text-text-subtle">
                {t("eval.scenarioCount", { count: report.data?.scenario_count ?? latest.scenario_count })} ·{" "}
                {t("eval.adversarialCount", {
                  count: report.data?.adversarial_count ?? latest.adversarial_count,
                })}
              </p>
            </div>

            <StatCards metrics={report.data?.metrics ?? latest.metrics} />

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <FilterPills
                label={t("eval.filter.result")}
                value={resultFilter}
                options={RESULT_FILTERS}
                onChange={setResultFilter}
              />
              <FilterPills
                label={t("eval.filter.kind")}
                value={kindFilter}
                options={KIND_FILTERS}
                onChange={setKindFilter}
              />
            </div>

            <HistoryCharts reports={reports.data?.items ?? []} />

            {report.isError ? (
              <ErrorBanner onRetry={() => void report.refetch()} />
            ) : report.isLoading ? (
              <Skeleton lines={6} label={t("eval.loading")} />
            ) : report.data ? (
              <ScenarioTable
                key={`${reportId}-${resultFilter}-${kindFilter}`}
                scenarios={filteredScenarios}
                selectedId={selectedScenario?.id}
                onSelect={setSelectedScenario}
              />
            ) : null}
          </>
        )}
      </div>

      <ScenarioDrawer
        scenario={selectedScenario}
        open={Boolean(selectedScenario)}
        onOpenChange={(open) => {
          if (!open) setSelectedScenario(null);
        }}
      />
    </div>
  );
}
