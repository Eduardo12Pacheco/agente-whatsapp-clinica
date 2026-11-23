import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";

export type ModelStatus = {
  ok: boolean;
  provider?: string;
  model?: string;
  reachable?: boolean;
  model_present?: boolean;
  detail?: string | null;
  latency_ms?: number;
};

export type SettingsPayload = {
  model: {
    provider: "ollama" | "openai" | "fake";
    chat_model: string;
    embed_provider: "ollama" | "openai" | "fake";
    embed_model: string;
    ollama_url: string;
    openai_model: string;
    openai_key_configured: boolean;
    status: ModelStatus | null;
  };
  channels: {
    simulator: { enabled: boolean; state: string };
    webjs: { enabled: boolean; state: string };
  };
  clock: { mode: "system" | "demo" | "frozen"; now: string };
  demo: boolean;
  data: { configured: boolean; name: string };
  about: { version: string; python: string; data_dir: string };
};

export type ChannelStatus = {
  enabled: boolean;
  state: string;
  qr_data_url: string | null;
  qr_updated_at: string | null;
  me: { phone_last4?: string } | null;
  since: string | null;
  reconnect_attempts: number;
  sidecar_reachable: boolean;
  detail?: string | null;
};

export type PolicyTool = {
  name: string;
  purpose: string;
  requires_verified: boolean;
  risk: string;
  risk_es: string;
  approval_rule: string | null;
  system_only: boolean;
  max_result_class: string;
  rate_limited: boolean;
};

export type PolicyPayload = {
  tools: PolicyTool[];
  approval_rules: { rule: string; description: string }[];
  classification: { level: string; name: string; examples: string; rule: string }[];
};

export type User = {
  id: string;
  username: string;
  role: "recepcion" | "clinician" | "admin";
  disabled: boolean;
  created_at: string | null;
};

export type ModelUpdate = {
  provider?: "ollama" | "openai" | "fake";
  chat_model?: string;
  embed_provider?: "ollama" | "openai" | "fake";
  embed_model?: string;
  ollama_url?: string;
  openai_model?: string;
};

export function useSettings(enabled = true) {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => apiFetch<SettingsPayload>("/settings"),
    enabled,
  });
}

export function usePolicy() {
  return useQuery({
    queryKey: ["policy"],
    queryFn: () => apiFetch<PolicyPayload>("/policy"),
    staleTime: 60_000,
  });
}

export function useUsers(enabled = true) {
  return useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<{ items: User[]; next_cursor: string | null }>("/users"),
    enabled,
  });
}

export function useWebjsStatus(enabled: boolean) {
  return useQuery({
    queryKey: ["channel-status"],
    queryFn: () => apiFetch<ChannelStatus>("/channels/webjs/status"),
    enabled,
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      return state === "ready" || state === "disabled" ? false : 2_000;
    },
  });
}

export function useUpdateModel() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ModelUpdate) =>
      apiFetch<SettingsPayload>("/settings/model", { method: "PUT", body: payload }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["settings"] }),
  });
}

export function useTestModel() {
  return useMutation({
    mutationFn: () =>
      apiFetch<{ ok: boolean; latency_ms: number; detail: string | null }>(
        "/settings/model/test",
        { method: "POST" },
      ),
  });
}

export function useSaveOpenAIKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (apiKey: string) =>
      apiFetch<{ configured: boolean }>("/settings/openai-key", {
        method: "PUT",
        body: { api_key: apiKey },
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["settings"] }),
  });
}

export function useLinkWebjs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (textVersion: string) =>
      apiFetch<{ state: string }>("/channels/webjs/link", {
        method: "POST",
        body: { acknowledge_tos_risk: true, text_version: textVersion },
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["channel-status"] }),
  });
}

export function useUnlinkWebjs() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ state: string }>("/channels/webjs/unlink", { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["channel-status"] }),
  });
}

export function useSeedData() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ counts: Record<string, number>; inserted_rows: number }>(
        "/settings/data/seed",
        { method: "POST", body: { reset: false } },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["patients"] });
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}

export function useCreateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { username: string; role: User["role"]; password: string }) =>
      apiFetch<User>("/users", { method: "POST", body: payload }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useAdvanceClock() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (minutes: number) =>
      apiFetch<{ mode: string; now: string }>("/clock/advance", {
        method: "POST",
        body: { minutes },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["clock"] });
      void queryClient.invalidateQueries({ queryKey: ["ready"] });
    },
  });
}

export function useResetClock() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<{ mode: string; now: string }>("/clock/reset", { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["clock"] });
      void queryClient.invalidateQueries({ queryKey: ["ready"] });
    },
  });
}
