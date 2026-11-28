import { useMemo, useState } from "react";
import { Link } from "react-router";

import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { Table, TBody, TD, TH, THead, TR, TableEmpty } from "@/components/Table";
import { ScrollText, Download, MessageSquareText } from "@/components/icons";
import { ShortId } from "@/components/ShortId";
import { t, type I18nKey } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";
import { formatDayTime } from "@/lib/format";
import { auditEventLabel } from "@/lib/labels";
import { cn } from "@/lib/cn";

import { AuditDrawer } from "./AuditDrawer";
import { ChainStatusCard } from "./ChainStatusCard";
import {
  EMPTY_AUDIT_FILTERS,
  auditExportUrl,
  useAudit,
  useAuditVerify,
  type AuditEntry,
  type AuditFilters,
} from "./queries";

const ACTORS: { value: string; key: I18nKey }[] = [
  { value: "patient", key: "audit.actor.patient" },
  { value: "agent", key: "audit.actor.agent" },
  { value: "operator", key: "audit.actor.operator" },
  { value: "system", key: "audit.actor.system" },
];

function actorLabel(value: string): string {
  const actor = ACTORS.find((item) => item.value === value);
  return actor ? t(actor.key) : value;
}

/** Auditoría: chain status, filters, table, drawer and CSV export (S64). */
export function AuditPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_AUDIT_FILTERS);
  const [cursorStack, setCursorStack] = useState<string[]>([]);
  const [selected, setSelected] = useState<AuditEntry | null>(null);
  const cursor = cursorStack[cursorStack.length - 1] ?? null;
  const audit = useAudit(filters, cursor);
  const verify = useAuditVerify(isAdmin);
  const items = useMemo(() => audit.data?.items ?? [], [audit.data]);

  const update = (patch: Partial<AuditFilters>) => {
    setFilters((current) => ({ ...current, ...patch }));
    setCursorStack([]);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("pages.auditoria.title")}</h1>
        {isAdmin ? (
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void verify.refetch()}
              disabled={verify.isFetching}
            >
              {verify.isFetching ? t("audit.verifying") : t("audit.verify")}
            </Button>
            <a href={auditExportUrl(filters)} download>
              <Button variant="secondary" size="sm" icon={<Download className="size-4" />}>
                {t("audit.export")}
              </Button>
            </a>
          </div>
        ) : null}
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-6">
        <ChainStatusCard verify={verify.data} fallbackCount={items.length} />

        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Select
            label={t("audit.filter.actor")}
            value={filters.actor || "all"}
            options={[
              { value: "all", label: t("audit.filter.allActors") },
              ...ACTORS.map((actor) => ({ value: actor.value, label: t(actor.key) })),
            ]}
            onValueChange={(value) => update({ actor: value === "all" ? "" : value })}
          />
          <Input
            label={t("audit.filter.event")}
            value={filters.event}
            onChange={(event) => update({ event: event.target.value })}
          />
          <Input
            label={t("audit.filter.conversation")}
            value={filters.conversationId}
            onChange={(event) => update({ conversationId: event.target.value })}
          />
          <Input
            label={t("audit.filter.from")}
            type="date"
            value={filters.from}
            onChange={(event) => update({ from: event.target.value })}
          />
          <Input
            label={t("audit.filter.to")}
            type="date"
            value={filters.to}
            onChange={(event) => update({ to: event.target.value })}
          />
        </div>

        {audit.isError ? <ErrorBanner onRetry={() => void audit.refetch()} /> : null}

        {audit.isLoading ? (
          <div className="rounded-[var(--radius-card)] border border-[var(--border)] p-4">
            <Skeleton lines={10} label={t("audit.loading")} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={ScrollText}
            title={t("audit.emptyTitle")}
            description={t("audit.emptyBody")}
          />
        ) : (
          <Table aria-label={t("pages.auditoria.title")}>
            <THead>
              <TR>
                <TH>{t("audit.col.time")}</TH>
                <TH>{t("audit.col.actor")}</TH>
                <TH>{t("audit.col.event")}</TH>
                <TH>{t("audit.col.conversation")}</TH>
                <TH>{t("audit.col.hash")}</TH>
              </TR>
            </THead>
            <TBody>
              {items.length === 0 ? (
                <TableEmpty colSpan={5} message={t("audit.noResults")} />
              ) : (
                items.map((entry) => (
                  <TR
                    key={entry.seq}
                    onClick={() => setSelected(entry)}
                    className={cn(selected?.seq === entry.seq && "bg-[var(--accent-soft)]")}
                  >
                    <TD className="whitespace-nowrap">{formatDayTime(entry.ts)}</TD>
                    <TD className="whitespace-nowrap">
                      {entry.actor_type === "patient" ? (
                        t("audit.actor.patient")
                      ) : (
                        <>
                          {actorLabel(entry.actor_type)}
                          <span className="ml-2 font-mono type-caption text-text-muted">
                            {entry.actor_id}
                          </span>
                        </>
                      )}
                    </TD>
                    <TD>
                      <span className="block text-text">{auditEventLabel(entry.event)}</span>
                      <span className="block font-mono type-caption text-text-muted">
                        {entry.event}
                      </span>
                    </TD>
                    <TD>
                      {entry.conversation_id ? (
                        <span
                          className="flex items-center gap-1"
                          onClick={(event) => event.stopPropagation()}
                        >
                          <ShortId value={entry.conversation_id} />
                          <Link
                            to={`/bandeja/${entry.conversation_id}`}
                            title={t("audit.openConversation")}
                            aria-label={t("audit.openConversation")}
                            className="inline-flex size-7 items-center justify-center rounded-[var(--radius-input)] text-text-muted hover:bg-[var(--surface-2)] hover:text-text focus-visible:outline-none focus-visible:ring-[var(--focus-ring)]"
                          >
                            <MessageSquareText className="size-3.5" aria-hidden="true" />
                          </Link>
                        </span>
                      ) : (
                        "—"
                      )}
                    </TD>
                    <TD>
                      <ShortId value={entry.hash} />
                    </TD>
                  </TR>
                ))
              )}
            </TBody>
          </Table>
        )}

        <div className="flex items-center justify-end gap-2">
          <Button
            variant="secondary"
            size="sm"
            disabled={cursorStack.length === 0}
            onClick={() => setCursorStack((stack) => stack.slice(0, -1))}
          >
            {t("patients.previous")}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!audit.data?.next_cursor}
            onClick={() => setCursorStack((stack) => [...stack, audit.data?.next_cursor ?? ""])}
          >
            {t("patients.next")}
          </Button>
        </div>
      </div>

      <AuditDrawer
        entry={selected}
        open={Boolean(selected)}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      />
    </div>
  );
}
