import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";

export type AuditEntry = {
  seq: number;
  ts: string;
  actor_type: string;
  actor_id: string;
  event: string;
  conversation_id: string | null;
  target: string | null;
  details: Record<string, unknown>;
  prev_hash: string;
  hash: string;
};

export type AuditPage = { items: AuditEntry[]; next_cursor: string | null };

export type AuditVerify = {
  ok: boolean;
  count: number;
  first_broken_seq: number | null;
  reason: string | null;
};

export type AuditFilters = {
  actor: string;
  event: string;
  conversationId: string;
  from: string;
  to: string;
};

export const EMPTY_AUDIT_FILTERS: AuditFilters = {
  actor: "",
  event: "",
  conversationId: "",
  from: "",
  to: "",
};

export function useAudit(filters: AuditFilters, cursor: string | null) {
  return useQuery({
    queryKey: ["audit", filters, cursor],
    queryFn: () =>
      apiFetch<AuditPage>("/audit", {
        query: {
          actor: filters.actor || undefined,
          event: filters.event || undefined,
          conversation_id: filters.conversationId || undefined,
          from: filters.from || undefined,
          to: filters.to || undefined,
          cursor: cursor || undefined,
          limit: 50,
        },
      }),
  });
}

export function useAuditVerify(enabled: boolean) {
  return useQuery({
    queryKey: ["audit", "verify"],
    queryFn: () => apiFetch<AuditVerify>("/audit/verify"),
    enabled,
    retry: false,
  });
}

/** Build the CSV export URL with the current filters. */
export function auditExportUrl(filters: AuditFilters): string {
  const params = new URLSearchParams();
  if (filters.actor) params.set("actor", filters.actor);
  if (filters.event) params.set("event", filters.event);
  if (filters.conversationId) params.set("conversation_id", filters.conversationId);
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  const query = params.toString();
  return `/api/v1/audit/export.csv${query ? `?${query}` : ""}`;
}
