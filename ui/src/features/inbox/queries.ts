import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import { queryKeys } from "@/api/queries";

export type ConversationStatus = "bot" | "human" | "pending_approval" | "locked" | "closed";

export type PatientPayload = {
  id: string;
  full_name: string;
  cedula: string;
  birth_date: string | null;
  sex: string | null;
  phone: string | null;
  email: string | null;
  preferred_branch: string | null;
  preferred_branch_name?: string | null;
  insurer: string | null;
  guardian_name: string | null;
  guardian_cedula: string | null;
  consent_lopdp_at: string | null;
  reminder_opt_in: boolean;
  has_referral: boolean;
};

export type VerificationPayload = {
  status?: "anonymous" | "verified" | "locked";
  patient_id?: string | null;
  acting_as?: string | null;
  locked_until?: string | null;
  [key: string]: unknown;
};

export type ConversationSummary = {
  id: string;
  channel: string;
  external_chat_id: string;
  display_name: string | null;
  patient_id: string | null;
  status: ConversationStatus;
  verification: VerificationPayload;
  owner_user_id: string | null;
  risk_score: number;
  notice_sent_at: string | null;
  last_activity_at: string | null;
  unread_count: number;
  open_reminder_id: string | null;
  scenario_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  last_message_preview: string | null;
  phone_match: { patient_id: string; matches: boolean } | null;
  patient: PatientPayload | null;
};

export type MessagePayload = {
  id: string;
  conversation_id: string;
  direction: "in" | "out";
  sender: "patient" | "agent" | "operator" | "system";
  kind: string;
  body: string;
  meta: Record<string, unknown>;
  created_at: string | null;
};

export type TicketPayload = {
  id: string;
  conversation_id: string;
  reason: string;
  priority: string;
  summary: string;
  status: string;
  created_at: string | null;
  taken_by: string | null;
  closed_at: string | null;
};

export type AppointmentPayload = {
  id: string;
  patient_id: string;
  patient_name?: string | null;
  practitioner_id: string;
  practitioner_name?: string | null;
  branch_code: string;
  branch_name?: string | null;
  service_code: string;
  service_name?: string | null;
  start_at: string;
  end_at: string;
  status: string;
  confirmed_at?: string | null;
};

export type ConversationDetail = ConversationSummary & {
  ticket: TicketPayload | null;
  appointments: AppointmentPayload[];
};

export type ToolCallPayload = {
  type: "tool_call";
  tool: string;
  decision: string;
  rule: string | null;
  code: string | null;
  args: Record<string, unknown>;
  duration_ms: number;
};

export type PolicyDecisionPayload = {
  type?: string;
  tool?: string;
  decision?: string;
  code?: string | null;
  rule?: string | null;
};

export type AgentContextPayload = {
  conversation_id: string;
  intent: string | null;
  retrieval: {
    confidence: number;
    sources?: { doc_id: string; title: string; score: number }[];
  } | null;
  tool_calls: ToolCallPayload[];
  policy_decisions: PolicyDecisionPayload[];
  risk_score: number;
  verification: VerificationPayload;
  last_run_id: string | null;
  trace: string | null;
};

export type ClinicalRecordPayload = {
  id: string;
  patient_id: string;
  allergies: string;
  treatment_plan: string;
  notes: string;
  last_diagnosis: string;
  updated_at: string | null;
};

export type ConversationPage = { items: ConversationSummary[]; next_cursor: string | null };
export type MessagePage = { items: MessagePayload[]; next_cursor: string | null };
export type KnowledgeChunk = {
  id: number;
  doc_id: string;
  title: string;
  heading: string;
  text: string;
  classification: string;
  score: number;
};

export function useConversations(query: string, enabled = true) {
  return useQuery({
    queryKey: [...queryKeys.conversations, query],
    queryFn: () =>
      apiFetch<ConversationPage>("/conversations", {
        query: { limit: 100, q: query || undefined },
      }),
    enabled,
  });
}

export function useConversation(id: string | null) {
  return useQuery({
    queryKey: id ? queryKeys.conversation(id) : ["conversation", "none"],
    queryFn: () => apiFetch<ConversationDetail>(`/conversations/${id}`),
    enabled: Boolean(id),
  });
}

export function useMessages(id: string | null) {
  return useInfiniteQuery({
    queryKey: id ? queryKeys.messages(id) : ["messages", "none"],
    queryFn: ({ pageParam }) =>
      apiFetch<MessagePage>(`/conversations/${id}/messages`, {
        query: { limit: 50, cursor: pageParam || undefined },
      }),
    initialPageParam: "" as string,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled: Boolean(id),
  });
}

export function useAgentContext(id: string | null, enabled = true) {
  return useQuery({
    queryKey: ["agent-context", id],
    queryFn: () => apiFetch<AgentContextPayload>(`/conversations/${id}/agent-context`),
    enabled: Boolean(id) && enabled,
  });
}

export function usePatient(id: string | null, enabled = true) {
  return useQuery({
    queryKey: ["patient", id],
    queryFn: () => apiFetch<{ patient: PatientPayload }>(`/patients/${id}`),
    enabled: Boolean(id) && enabled,
  });
}

export function useClinicalRecord(id: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["clinical", id],
    queryFn: () => apiFetch<ClinicalRecordPayload>(`/patients/${id}/clinical`),
    enabled: Boolean(id) && enabled,
    retry: false,
  });
}

function useConversationAction(path: "takeover" | "return" | "close") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch<ConversationDetail>(`/conversations/${id}/${path}`, {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      void queryClient.invalidateQueries({ queryKey: ["conversation"] });
    },
  });
}

export function useTakeover() {
  return useConversationAction("takeover");
}

export function useReturnToAgent() {
  return useConversationAction("return");
}

export function useCloseConversation() {
  return useConversationAction("close");
}

export function useSendOperatorMessage(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (text: string) =>
      apiFetch<MessagePayload>(`/conversations/${id}/messages`, {
        method: "POST",
        body: { text },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.messages(id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversation(id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
    },
  });
}

export async function markConversationRead(id: string): Promise<void> {
  await apiFetch<void>(`/conversations/${id}/read`, { method: "POST" });
}
