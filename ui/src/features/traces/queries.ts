import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";

export type TraceStep = {
  node: string;
  started_at?: string;
  duration_ms: number;
  status: "ok" | "error";
  summary?: string;
  data?: unknown;
};

export type TracePolicyDecision = {
  tool: string;
  decision: string;
  code?: string | null;
  rule?: string | null;
};

export type TraceRecord = {
  id: string;
  conversation_id: string;
  run_id: string;
  started_at: string;
  duration_ms: number;
  status: "ok" | "error";
  model: string;
  input_tokens: number;
  output_tokens: number;
  steps: TraceStep[];
  policy: { decisions?: TracePolicyDecision[] } & Record<string, unknown>;
};

export type TracePage = { items: TraceRecord[]; next_cursor: string | null };

export function useTraces() {
  return useQuery({
    queryKey: ["traces", "list"],
    queryFn: () => apiFetch<TracePage>("/traces", { query: { limit: 50 } }),
  });
}

export function useTrace(runId: string | undefined) {
  return useQuery({
    queryKey: ["traces", "detail", runId],
    queryFn: () => apiFetch<TraceRecord>(`/traces/${encodeURIComponent(runId ?? "")}`),
    enabled: Boolean(runId),
  });
}
