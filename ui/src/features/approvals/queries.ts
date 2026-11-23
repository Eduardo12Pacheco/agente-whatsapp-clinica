import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import { queryKeys } from "@/api/queries";

export type ApprovalRisk = "low" | "medium" | "high";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired";

export type ApprovalPayload = {
  id: string;
  conversation_id: string;
  tool: string;
  args: Record<string, unknown>;
  patient_id: string | null;
  risk: ApprovalRisk;
  rule: string | null;
  description: string;
  status: ApprovalStatus;
  reason: string | null;
  requested_at: string | null;
  expires_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
};

export type ApprovalPage = { items: ApprovalPayload[]; next_cursor: string | null };

export function useApprovals(status: "pending" | "resolved") {
  return useQuery({
    queryKey: [...queryKeys.approvals, status],
    queryFn: () => apiFetch<ApprovalPage>("/approvals", { query: { status } }),
    refetchInterval: status === "pending" ? 10_000 : false,
  });
}

export function useApproveApproval() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ approval: ApprovalPayload }>(`/approvals/${id}/approve`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.approvals });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      void queryClient.invalidateQueries({ queryKey: ["conversation"] });
      void queryClient.invalidateQueries({ queryKey: ["simulator"] });
    },
  });
}

export function useRejectApproval() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      apiFetch<{ approval: ApprovalPayload }>(`/approvals/${id}/reject`, {
        method: "POST",
        body: { reason },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.approvals });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      void queryClient.invalidateQueries({ queryKey: ["conversation"] });
      void queryClient.invalidateQueries({ queryKey: ["simulator"] });
    },
  });
}
