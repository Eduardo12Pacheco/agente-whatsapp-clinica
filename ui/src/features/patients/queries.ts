import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import { queryKeys } from "@/api/queries";
import type {
  ClinicalRecordPayload,
  ConversationSummary,
  PatientPayload,
} from "@/features/inbox/queries";

export type PatientAppointment = {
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
  created_via?: string | null;
  created_conversation_id?: string | null;
};

export type PatientListItem = PatientPayload & {
  appointment_count?: number;
  next_appointment?: PatientAppointment | null;
};

export type PatientPage = { items: PatientListItem[]; next_cursor: string | null };

export type PatientDetail = {
  patient: PatientPayload;
  appointments: PatientAppointment[];
  conversations: ConversationSummary[];
  consent: { lopdp_at: string | null; text_version: string | null };
};

export function usePatients(query: string, cursor: string | null) {
  return useQuery({
    queryKey: [...queryKeys.patients, query, cursor],
    queryFn: () =>
      apiFetch<PatientPage>("/patients", {
        query: { q: query || undefined, limit: 50, cursor: cursor || undefined },
      }),
  });
}

export function usePatientDetail(id: string | null) {
  return useQuery({
    queryKey: ["patient-detail", id],
    queryFn: () => apiFetch<PatientDetail>(`/patients/${id}`),
    enabled: Boolean(id),
  });
}

export function usePatientClinical(id: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["patient-clinical", id],
    queryFn: () => apiFetch<ClinicalRecordPayload>(`/patients/${id}/clinical`),
    enabled: Boolean(id) && enabled,
    retry: false,
  });
}

export function useErasePatient(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ erased_at: string }>(`/patients/${id}/erase`, {
        method: "POST",
        body: { confirm_id: id },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["patients"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      void queryClient.invalidateQueries({ queryKey: ["patient-detail", id] });
    },
  });
}
