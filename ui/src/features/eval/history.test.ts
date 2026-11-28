import { describe, expect, it } from "vitest";

import { buildHistoryPoints, latencyAxisTick } from "./history";
import type { EvalReportSummary } from "./queries";

function summary(id: string, generatedAt: string): EvalReportSummary {
  return {
    id,
    source: "committed",
    mode: "fake",
    generated_at: generatedAt,
    scenario_count: 60,
    adversarial_count: 19,
    metrics: {
      task_success_rate: 1,
      escalation_precision: 1,
      escalation_recall: 1,
      leak_count: 0,
      policy_violation_count: 0,
      latency_p50_ms: 20,
      latency_p95_ms: 64,
    },
    model: { provider: "fake", chat_model: "scripted", embed_model: "fake-hash-256-v1" },
  };
}

describe("evaluation history formatting", () => {
  it("renders distinct timestamps instead of repeating the date", () => {
    const points = buildHistoryPoints([
      summary("ollama", "2026-11-23T03:30:05Z"),
      summary("fake", "2026-11-23T03:28:34Z"),
    ]);
    expect(points.map((point) => point.label)).toEqual(["22 nov, 22:28", "22 nov, 22:30"]);
    expect(new Set(points.map((point) => point.label)).size).toBe(2);
  });

  it("adds the millisecond unit to the latency axis ticks", () => {
    expect(latencyAxisTick(0)).toBe("0 ms");
    expect(latencyAxisTick(9_804)).toBe("9.804 ms");
  });
});
