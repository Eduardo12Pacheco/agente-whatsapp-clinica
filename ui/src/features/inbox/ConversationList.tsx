import { Avatar } from "@/components/Avatar";
import { StatusBadge } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { MessageSquareText, Search, Smartphone } from "@/components/icons";
import { Input } from "@/components/Input";
import { Pane } from "@/components/Pane";
import { Skeleton } from "@/components/Skeleton";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatRelative } from "@/lib/format";

import type { InboxCounts, InboxFilter } from "./filters";
import { conversationName, INBOX_FILTERS } from "./filters";
import type { ConversationSummary } from "./queries";

export type ConversationListProps = {
  items: ConversationSummary[];
  counts: InboxCounts;
  activeId: string | null;
  activeIndex: number;
  query: string;
  filter: InboxFilter;
  loading: boolean;
  error: boolean;
  onQueryChange: (value: string) => void;
  onFilterChange: (filter: InboxFilter) => void;
  onRetry: () => void;
  onSelect: (conversation: ConversationSummary) => void;
  now?: string;
  className?: string;
};

function filterLabel(filter: InboxFilter): string {
  if (filter === "bot") return t("inbox.filter.bot");
  if (filter === "human") return t("inbox.filter.human");
  if (filter === "pending_approval") return t("inbox.filter.pending_approval");
  if (filter === "locked") return t("inbox.filter.locked");
  return t("inbox.filter.all");
}

/** 320 px conversation list with search, status pills and j/k navigation. */
export function ConversationList({
  items,
  counts,
  activeId,
  activeIndex,
  query,
  filter,
  loading,
  error,
  onQueryChange,
  onFilterChange,
  onRetry,
  onSelect,
  now,
  className,
}: ConversationListProps) {
  return (
    <Pane
      aria-label={t("inbox.title")}
      className={cn("w-full border-r lg:w-80", className)}
      title={
        <h1 className="type-h3 text-text">
          {t("inbox.title")}
          <span className="ml-2 type-caption font-normal text-text-subtle">
            {t("inbox.count", { count: counts.all })}
          </span>
        </h1>
      }
    >
      <div className="flex flex-col gap-3 border-b border-[var(--border)] p-3">
        <Input
          type="search"
          label={t("inbox.searchLabel")}
          placeholder={t("inbox.searchPlaceholder")}
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          className="h-9"
        />
        <div className="flex flex-wrap gap-1" role="group" aria-label={t("inbox.title")}>
          {INBOX_FILTERS.map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => onFilterChange(value)}
              className={cn(
                "inline-flex h-7 items-center gap-1 rounded-[var(--radius-pill)] px-2.5 type-caption transition-colors",
                filter === value
                  ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "bg-[var(--surface-2)] text-text-muted hover:text-text",
              )}
            >
              {filterLabel(value)}
              <span className="tabular text-text-subtle">{counts[value]}</span>
            </button>
          ))}
        </div>
      </div>
      {error ? (
        <div className="p-3">
          <ErrorBanner onRetry={onRetry} />
        </div>
      ) : loading ? (
        <div className="flex flex-col gap-3 p-3" aria-label={t("inbox.listLoading")}>
          {Array.from({ length: 6 }, (_, index) => (
            <div key={index} className="flex items-center gap-3">
              <Skeleton className="size-9 shrink-0 rounded-full" lines={1} label="" />
              <div className="flex min-w-0 flex-1 flex-col gap-2">
                <Skeleton lines={2} label="" />
              </div>
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Search}
          title={query ? t("inbox.noResults") : t("inbox.emptyTitle")}
          description={query ? undefined : t("inbox.emptyBody")}
        />
      ) : (
        <ul aria-label={t("inbox.title")}>
          {items.map((item, index) => {
            const name = conversationName(item) ?? t("inbox.unknown");
            const ChannelIcon = item.channel === "webjs" ? MessageSquareText : Smartphone;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  data-conversation-id={item.id}
                  data-active={item.id === activeId || index === activeIndex || undefined}
                  aria-current={item.id === activeId ? "true" : undefined}
                  onClick={() => onSelect(item)}
                  className={cn(
                    "flex h-[72px] w-full items-center gap-3 border-b border-[var(--border)] px-3 text-left transition-colors duration-[var(--motion-hover)] hover:bg-[var(--surface-2)]",
                    (item.id === activeId || index === activeIndex) && "bg-[var(--accent-soft)]",
                  )}
                >
                  <span className="relative shrink-0">
                    <Avatar name={name} />
                    {item.unread_count > 0 ? (
                      <span
                        className="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-[var(--accent)]"
                        aria-label={t("inbox.unread", { count: item.unread_count })}
                      />
                    ) : null}
                  </span>
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="flex items-center gap-1.5">
                      <span title={name} className="truncate type-body font-semibold text-text">
                        {name}
                      </span>
                      <ChannelIcon
                        className="size-3.5 shrink-0 text-text-subtle"
                        aria-label={
                          item.channel === "webjs"
                            ? t("inbox.channel.webjs")
                            : t("inbox.channel.simulator")
                        }
                      />
                    </span>
                    <span
                      title={item.last_message_preview ?? t("inbox.noMessages")}
                      className="truncate type-small text-text-muted"
                    >
                      {item.last_message_preview ?? t("inbox.noMessages")}
                    </span>
                  </span>
                  <span className="flex shrink-0 flex-col items-end gap-1">
                    <Volatile className="type-caption text-text-muted">
                      {formatRelative(item.last_activity_at, now ? new Date(now) : undefined)}
                    </Volatile>
                    <StatusBadge status={item.status} />
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Pane>
  );
}
