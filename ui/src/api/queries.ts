import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./client";

export type UserPayload = {
  id: string;
  username: string;
  role: "recepcion" | "clinician" | "admin";
  disabled: boolean;
  created_at: string | null;
};

export type MeResponse = {
  user: UserPayload;
  csrf_token: string;
  demo: boolean;
  now?: string;
  clock?: string;
};

export type ReadyResponse = {
  ready: boolean;
  checks: Record<string, boolean>;
  model: {
    ok: boolean;
    provider?: string;
    model?: string;
    reachable?: boolean;
    model_present?: boolean;
    detail?: string | null;
  };
  now: string;
};

export type ClockResponse = { mode: "system" | "demo" | "frozen"; now: string };

export type ClinicBranch = { code: string; name: string; address: string };

export type ClinicPractitioner = {
  id: string;
  name: string;
  specialty: string;
  schedule: Record<string, string>;
};

export type ClinicService = {
  code: string;
  name: string;
  duration_min: number;
  price_usd: number;
};

export type ClinicPayload = {
  clinic: { name: string; short_name: string; city: string; timezone: string; currency: string };
  branches: ClinicBranch[];
  practitioners: ClinicPractitioner[];
  services: ClinicService[];
};

export const queryKeys = {
  me: ["me"] as const,
  ready: ["ready"] as const,
  clock: ["clock"] as const,
  conversations: ["conversations"] as const,
  conversation: (id: string) => ["conversation", id] as const,
  messages: (id: string) => ["messages", id] as const,
  approvals: ["approvals"] as const,
  patients: ["patients"] as const,
  audit: ["audit"] as const,
  traces: ["traces"] as const,
  eval: ["eval"] as const,
  channelStatus: ["channel-status"] as const,
};

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => apiFetch<MeResponse>("/auth/me"),
    retry: false,
  });
}

export function useReady() {
  return useQuery({
    queryKey: queryKeys.ready,
    queryFn: () => apiFetch<ReadyResponse>("/ready"),
    refetchInterval: 30_000,
    staleTime: 15_000,
  });
}

/** Public clinic catalogue used to turn branch/service/staff codes into names. */
export function useClinicCatalog() {
  return useQuery({
    queryKey: ["clinic-catalog"],
    queryFn: () => apiFetch<ClinicPayload>("/clinic"),
    staleTime: 5 * 60_000,
  });
}

export function useClock() {
  return useQuery({
    queryKey: queryKeys.clock,
    queryFn: () => apiFetch<ClockResponse>("/clock"),
    refetchInterval: 30_000,
  });
}
