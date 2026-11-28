import { useParams } from "react-router";

import { Badge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Pane } from "@/components/Pane";
import { ShortId } from "@/components/ShortId";
import { Skeleton } from "@/components/Skeleton";
import { Activity, CircleCheck, CircleX } from "@/components/icons";
import { t } from "@/i18n/es-EC";

import { RunDetail } from "./RunDetail";
import { RunList } from "./RunList";
import { useTrace, useTraces } from "./queries";

/** Trazas: run list plus the timeline detail of the selected run (S65). */
export function TracesPage() {
  const { runId } = useParams();
  const traces = useTraces();
  const detail = useTrace(runId);
  const items = traces.data?.items ?? [];

  return (
    <div className="flex min-h-0 flex-1">
      <Pane
        title={t("traces.listTitle")}
        className="w-80 shrink-0 border-r"
        aria-label={t("traces.listTitle")}
      >
        {traces.isLoading ? (
          <div className="p-4">
            <Skeleton lines={8} label={t("traces.loading")} />
          </div>
        ) : traces.isError ? (
          <div className="p-4">
            <ErrorBanner onRetry={() => void traces.refetch()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Activity}
            title={t("traces.emptyTitle")}
            description={t("traces.emptyBody")}
          />
        ) : (
          <RunList items={items} selectedRunId={runId} />
        )}
      </Pane>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-4">
          <h1 className="type-h1 text-text">{t("pages.trazas.title")}</h1>
          {detail.data ? (
            <div className="flex items-center gap-2">
              <Badge tone={detail.data.status === "ok" ? "success" : "danger"}>
                {detail.data.status === "ok" ? (
                  <CircleCheck className="size-3" aria-hidden="true" />
                ) : (
                  <CircleX className="size-3" aria-hidden="true" />
                )}
                {detail.data.status === "ok" ? t("traces.status.ok") : t("traces.status.error")}
              </Badge>
              <ShortId value={detail.data.run_id} />
            </div>
          ) : null}
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {!runId ? (
            <EmptyState
              icon={Activity}
              title={t("traces.selectTitle")}
              description={t("traces.selectBody")}
            />
          ) : detail.isLoading ? (
            <Skeleton lines={10} label={t("traces.loading")} />
          ) : detail.isError ? (
            <ErrorBanner onRetry={() => void detail.refetch()} />
          ) : detail.data ? (
            <RunDetail trace={detail.data} />
          ) : null}
        </div>
      </section>
    </div>
  );
}
