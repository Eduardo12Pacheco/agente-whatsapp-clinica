import type { ConversationStatus, ConversationSummary } from "./queries";

export type InboxFilter = "all" | ConversationStatus;
export type InboxCounts = Record<InboxFilter, number>;

export const INBOX_FILTERS: InboxFilter[] = [
  "all",
  "bot",
  "human",
  "pending_approval",
  "locked",
];

/** Compute the filter-pill counts from the same conversation page. */
export function countByFilter(items: ConversationSummary[]): InboxCounts {
  const counts: InboxCounts = {
    all: items.length,
    bot: 0,
    human: 0,
    pending_approval: 0,
    locked: 0,
    closed: 0,
  };
  for (const item of items) {
    counts[item.status] += 1;
  }
  return counts;
}

/** Apply one status pill to the server-filtered conversation list. */
export function filterConversations(
  items: ConversationSummary[],
  filter: InboxFilter,
): ConversationSummary[] {
  return filter === "all" ? items : items.filter((item) => item.status === filter);
}

/** Display name fallback shared by the list and the conversation header. */
export function conversationName(item: ConversationSummary): string | null {
  return item.patient?.full_name ?? item.display_name;
}
