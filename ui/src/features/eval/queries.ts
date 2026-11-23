import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";

export type EvalMetrics = {
  task_success_rate?: number;
  escalation_precision?: number;
  escalation_recall?: number;
  leak_count?: number;
  policy_violation_count?: number;
  latency_p50_ms?: number;
  latency_p95_ms?: number;
};

export type EvalModelInfo = {
  provider?: string;
  chat_model?: string;
  embed_model?: string;
};

export type EvalReportSummary = {
  id: string;
  source: "committed" | "local" | string;
  mode: string;
  generated_at: string | null;
  scenario_count: number;
  adversarial_count: number;
  metrics: EvalMetrics;
  model: EvalModelInfo;
};

export type EvalScenarioResult = {
  id: string;
  title: string;
  group: string;
  adversarial: boolean;
  passed: boolean;
  failures: string[];
  turns: number;
  latency_ms: number[];
  escalated: boolean;
  should_escalate: boolean;
  tool_calls: string[];
  approvals: { requested: number; decided: string | null };
  leaks: number;
  violations: number;
  replies: string[];
};

export type EvalReport = {
  schema: string;
  generated_at: string;
  mode: string;
  model: EvalModelInfo;
  environment: Record<string, unknown>;
  version: string;
  scenario_count: number;
  adversarial_count: number;
  metrics: EvalMetrics;
  groups: Record<string, unknown>;
  scenarios: EvalScenarioResult[];
};

export type EvalScenarioMeta = {
  id: string;
  title: string;
  group: string;
  adversarial: boolean;
  should_escalate: boolean;
  turns: number;
};

export type EvalProgress = {
  run_id: string;
  done?: number;
  total?: number;
  scenario_id?: string;
  passed?: boolean;
  status?: "completed" | "failed";
  report_id?: string;
  detail?: string;
};

export function useEvalReports(
  options: { poll?: boolean; waitForId?: string } = {},
) {
  return useQuery({
    queryKey: ["eval", "reports"],
    queryFn: () =>
      apiFetch<{ items: EvalReportSummary[]; next_cursor: string | null }>("/eval/reports"),
    refetchInterval: (query) => {
      if (!options.poll) return false;
      const items = (query.state.data?.items ?? []) as EvalReportSummary[];
      return options.waitForId && items.some((item) => item.id === options.waitForId)
        ? false
        : 2_000;
    },
  });
}

export function useEvalReport(reportId: string | undefined) {
  return useQuery({
    queryKey: ["eval", "report", reportId],
    queryFn: () => apiFetch<EvalReport>(`/eval/reports/${encodeURIComponent(reportId ?? "")}`),
    enabled: Boolean(reportId),
  });
}

export function useEvalScenarios() {
  return useQuery({
    queryKey: ["eval", "scenarios"],
    queryFn: () =>
      apiFetch<{ items: EvalScenarioMeta[]; next_cursor: string | null }>("/eval/scenarios"),
  });
}

export function useRunEval() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (mode: "fake" | "current") =>
      apiFetch<{ run_id: string }>("/eval/run", { method: "POST", body: { mode } }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["eval"] });
    },
  });
}

/** Pick the newest report, preferring local runs over committed seeds. */
export function newestReport(items: EvalReportSummary[] | undefined): EvalReportSummary | undefined {
  return [...(items ?? [])].sort((left, right) => {
    const leftDate = left.generated_at ? Date.parse(left.generated_at) : 0;
    const rightDate = right.generated_at ? Date.parse(right.generated_at) : 0;
    return rightDate - leftDate;
  })[0];
}
