import { useState } from "react";

import { ChevronDown, ChevronRight, CircleCheck, CircleX } from "./icons";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import type { TraceStepView } from "@/lib/decisions";
import { formatDuration } from "@/lib/format";
import { traceStepDetail } from "@/lib/labels";

export type TraceStep = {
  node: string;
  status: "ok" | "error";
  durationMs: number;
  summary?: string;
  data?: unknown;
};

/** Vertical trace timeline with relative duration bars and Spanish steps (DESIGN §4/T28). */
export function TraceTimeline({ steps }: { steps: TraceStep[] }) {
  const [openIndex, setOpenIndex] = useState<number | null>(null);
  const slowest = Math.max(1, ...steps.map((step) => step.durationMs));
  return (
    <ol className="flex flex-col gap-2" data-testid="trace-timeline">
      {steps.map((step, index) => {
        const open = openIndex === index;
        const view: TraceStepView = { node: step.node, status: step.status, data: step.data };
        const detail = traceStepDetail(view);
        return (
          <li
            key={`${step.node}-${index}`}
            id={`paso-${index}`}
            data-testid="trace-step"
            className="flex scroll-mt-24 flex-col gap-1 rounded-[var(--radius-card)] border border-[var(--border)] p-3"
          >
            <div className="flex items-center gap-2">
              {step.status === "ok" ? (
                <CircleCheck className="size-4 text-[var(--success)]" aria-hidden="true" />
              ) : (
                <CircleX className="size-4 text-[var(--danger)]" aria-hidden="true" />
              )}
              <span className="type-small font-medium text-text">{detail.title}</span>
              <span className="ml-auto tabular type-caption text-text-subtle">
                {formatDuration(step.durationMs)}
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded bg-[var(--surface-2)]">
              <div
                data-testid="trace-duration-bar"
                className="h-full rounded bg-[var(--accent)]"
                style={{ width: `${Math.max(2, (step.durationMs / slowest) * 100)}%` }}
              />
            </div>
            <p className="type-caption text-text-muted">{detail.description}</p>
            {detail.code ? (
              <p className="font-mono type-caption text-text-subtle">{detail.code}</p>
            ) : null}
            {step.data !== undefined ? (
              <button
                type="button"
                className="inline-flex items-center gap-1 type-caption text-[var(--accent)]"
                aria-expanded={open}
                onClick={() => setOpenIndex(open ? null : index)}
              >
                {open ? (
                  <ChevronDown className="size-3" aria-hidden="true" />
                ) : (
                  <ChevronRight className="size-3" aria-hidden="true" />
                )}
                {t("trace.json")}
              </button>
            ) : null}
            {open ? (
              <pre
                className={cn(
                  "type-mono overflow-x-auto rounded bg-[var(--surface-2)] p-2 text-text-muted",
                )}
              >
                {JSON.stringify(step.data, null, 2)}
              </pre>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
