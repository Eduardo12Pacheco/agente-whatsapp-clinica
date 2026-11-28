import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { apiFetch } from "@/api/client";
import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Search, ShieldCheck } from "@/components/icons";
import { Input } from "@/components/Input";
import { t } from "@/i18n/es-EC";
import { formatMetric } from "@/lib/format";

import type { ConversationDetail, KnowledgeChunk } from "./queries";

type SearchResponse = { chunks: KnowledgeChunk[]; confidence: number };

/** Ticket tab: open ticket summary plus the operator protocol search (S84). */
export function TicketTab({ conversation }: { conversation: ConversationDetail }) {
  const [query, setQuery] = useState("");
  const search = useMutation({
    mutationFn: (value: string) =>
      apiFetch<SearchResponse>("/knowledge/search", {
        method: "POST",
        body: { scope: "operator", q: value, k: 5 },
      }),
  });
  const ticket = conversation.ticket;
  return (
    <div className="flex flex-col gap-4">
      <section className="flex flex-col gap-2">
        <h4 className="type-label text-text-subtle">{t("inbox.ticket.title")}</h4>
        {ticket ? (
          <div className="flex flex-col gap-2 rounded-[var(--radius-card)] border border-[var(--border)] p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1">
                <Badge tone={ticket.priority === "urgent" ? "danger" : "info"}>
                  {ticket.reason}
                </Badge>
                {ticket.priority === "urgent" ? (
                  <Badge tone="danger">{t("inbox.ticket.urgent")}</Badge>
                ) : null}
              </div>
              <span className="type-caption text-text-subtle">{ticket.status}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <span className="type-caption text-text-subtle">{t("inbox.ticket.summary")}</span>
              <p className="type-small text-text">{ticket.summary}</p>
            </div>
          </div>
        ) : (
          <p className="type-small text-text-muted">{t("inbox.ticket.none")}</p>
        )}
      </section>

      <section className="flex flex-col gap-2">
        <h4 className="inline-flex items-center gap-1.5 type-label text-text-subtle">
          <ShieldCheck className="size-3.5" aria-hidden="true" />
          {t("inbox.ticket.searchAction")}
        </h4>
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            const value = query.trim();
            if (value) search.mutate(value);
          }}
        >
          <Input
            label={t("inbox.ticket.search")}
            placeholder={t("inbox.ticket.search")}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            loading={search.isPending}
            disabled={!query.trim()}
            icon={<Search className="size-3.5" aria-hidden="true" />}
          >
            {t("inbox.ticket.searchAction")}
          </Button>
        </form>
        {search.isError ? <ErrorBanner message={t("inbox.ticket.searchError")} /> : null}
        {search.data && search.data.chunks.length === 0 ? (
          <EmptyState icon={Search} title={t("inbox.ticket.noResults")} />
        ) : null}
        {search.data && search.data.chunks.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {search.data.chunks.map((chunk) => (
              <li
                key={chunk.id}
                className="rounded-[var(--radius-input)] border border-[var(--border)] p-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate type-caption font-medium text-text" title={chunk.title}>
                    {chunk.title}
                  </span>
                  <span className="shrink-0 tabular type-caption text-text-subtle">
                    {formatMetric(chunk.score)}
                  </span>
                </div>
                <p title={chunk.text} className="mt-1 line-clamp-3 type-caption text-text-muted">
                  {chunk.text}
                </p>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
