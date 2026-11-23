import { useQueries } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { apiFetch } from "@/api/client";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { ShieldCheck } from "@/components/icons";
import { Skeleton } from "@/components/Skeleton";
import { t } from "@/i18n/es-EC";
import { useListNavigation } from "@/lib/hooks";
import type { ConversationDetail } from "@/features/inbox/queries";

import { ApprovalCard } from "./ApprovalCard";
import { ResolvedTable } from "./ResolvedTable";
import { useApprovals } from "./queries";
import { useServerNow } from "./useServerNow";

type ApprovalsTab = "pending" | "resolved";

/** Aprobaciones: pending cards sorted by expiry plus the resolved history. */
export function ApprovalsPage() {
  const [tab, setTab] = useState<ApprovalsTab>("pending");
  const now = useServerNow();
  const query = useApprovals(tab);
  const items = useMemo(() => query.data?.items ?? [], [query.data]);

  const conversations = useQueries({
    queries: (tab === "pending" ? items : []).map((item) => ({
      queryKey: ["approval-conversation", item.conversation_id],
      queryFn: () =>
        apiFetch<ConversationDetail>(`/conversations/${item.conversation_id}`),
      staleTime: 30_000,
    })),
  });

  const { activeIndex, setActiveIndex } = useListNavigation({
    count: items.length,
    enabled: tab === "pending",
  });

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("pages.aprobaciones.title")}</h1>
        <div className="flex items-center gap-2">
          {(["pending", "resolved"] as const).map((value) => (
            <Button
              key={value}
              size="sm"
              variant={tab === value ? "primary" : "secondary"}
              aria-pressed={tab === value}
              onClick={() => {
                setTab(value);
                setActiveIndex(-1);
              }}
            >
              {value === "pending" ? t("approvals.pending") : t("approvals.resolved")}
            </Button>
          ))}
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-6">
        <div className="mx-auto flex w-full max-w-[880px] flex-col gap-3">
          {query.isError ? <ErrorBanner onRetry={() => void query.refetch()} /> : null}

          {query.isLoading ? (
            <div className="flex flex-col gap-3" aria-label={t("approvals.loading")}>
              {[0, 1].map((index) => (
                <div
                  key={index}
                  className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-4"
                >
                  <Skeleton lines={4} label={t("approvals.loading")} />
                </div>
              ))}
            </div>
          ) : tab === "pending" ? (
            items.length === 0 ? (
              <EmptyState
                icon={ShieldCheck}
                title={t("approvals.emptyTitle")}
                description={t("approvals.emptyBody")}
              />
            ) : (
              items.map((item, index) => {
                const conversation = conversations[index]?.data;
                return (
                  <ApprovalCard
                    key={item.id}
                    approval={item}
                    patientName={
                      conversation?.patient?.full_name ?? conversation?.display_name ?? null
                    }
                    verified={conversation?.verification?.status === "verified"}
                    now={now}
                    active={activeIndex === index}
                  />
                );
              })
            )
          ) : (
            <ResolvedTable items={items} />
          )}
        </div>
      </div>
    </div>
  );
}
