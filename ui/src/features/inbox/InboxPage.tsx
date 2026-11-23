import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { Drawer } from "@/components/Drawer";
import { EmptyState } from "@/components/EmptyState";
import { Inbox } from "@/components/icons";
import { t } from "@/i18n/es-EC";
import { useClock } from "@/api/queries";
import { useAuth } from "@/lib/auth";
import { useDebouncedValue, useListNavigation } from "@/lib/hooks";
import { cn } from "@/lib/cn";

import { ConversationList } from "./ConversationList";
import { ConversationPane } from "./ConversationPane";
import { ContextPane } from "./ContextPane";
import {
  countByFilter,
  filterConversations,
  type InboxFilter,
} from "./filters";
import { useConversation, useConversations } from "./queries";

/** Bandeja: 3-pane inbox with live SSE invalidation and keyboard navigation. */
export function InboxPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const clock = useClock();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<InboxFilter>("all");
  const [contextOpen, setContextOpen] = useState(false);
  const debouncedQuery = useDebouncedValue(query, 250);

  const conversations = useConversations(debouncedQuery);
  const items = useMemo(() => conversations.data?.items ?? [], [conversations.data]);
  const counts = useMemo(() => countByFilter(items), [items]);
  const filtered = useMemo(() => filterConversations(items, filter), [items, filter]);

  const { activeIndex, setActiveIndex } = useListNavigation({
    count: filtered.length,
    enabled: !contextOpen,
    onActivate: (index) => {
      const item = filtered[index];
      if (item) navigate(`/bandeja/${item.id}`);
    },
  });

  useEffect(() => {
    setActiveIndex(-1);
  }, [debouncedQuery, filter, setActiveIndex]);

  useEffect(() => {
    if (activeIndex < 0) return;
    const item = filtered[activeIndex];
    if (item && item.id !== conversationId) navigate(`/bandeja/${item.id}`);
  }, [activeIndex, filtered, conversationId, navigate]);

  const conversation = useConversation(conversationId ?? null);

  return (
    <div className="flex min-h-0 flex-1">
      <ConversationList
        items={filtered}
        counts={counts}
        activeId={conversationId ?? null}
        activeIndex={activeIndex}
        query={query}
        filter={filter}
        loading={conversations.isLoading}
        error={conversations.isError}
        onQueryChange={setQuery}
        onFilterChange={setFilter}
        onRetry={() => void conversations.refetch()}
        onSelect={(item) => navigate(`/bandeja/${item.id}`)}
        now={clock.data?.now}
        className={cn(conversationId && "hidden lg:flex")}
      />

      {conversation.data ? (
        <ConversationPane
          conversation={conversation.data}
          role={user?.role ?? "recepcion"}
          currentUserId={user?.id ?? null}
          onOpenContext={() => setContextOpen(true)}
          onBack={() => navigate("/bandeja")}
        />
      ) : (
        <div className="hidden min-h-0 flex-1 items-center justify-center lg:flex">
          <EmptyState
            icon={Inbox}
            title={t("inbox.selectTitle")}
            description={t("inbox.selectBody")}
          />
        </div>
      )}

      {conversation.data ? (
        <ContextPane
          conversation={conversation.data}
          role={user?.role ?? "recepcion"}
          className="hidden xl:flex"
        />
      ) : null}

      {conversation.data ? (
        <Drawer
          open={contextOpen}
          onOpenChange={setContextOpen}
          title={t("inbox.context.title")}
        >
          <ContextPane conversation={conversation.data} role={user?.role ?? "recepcion"} />
        </Drawer>
      ) : null}
    </div>
  );
}
