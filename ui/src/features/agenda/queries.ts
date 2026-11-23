import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import type { PatientAppointment } from "@/features/patients/queries";

export type AgendaDay = {
  date: string;
  weekday: number;
  holiday: boolean;
  open: boolean;
  hours: string | null;
};

export type WorkingDay = { practitioner_id: string; weekday: number; branch: string };

export type AgendaPayload = {
  week_start: string;
  week_end: string;
  days: AgendaDay[];
  appointments: PatientAppointment[];
  holidays: string[];
  working: WorkingDay[];
};

export type ClinicPractitioner = {
  id: string;
  name: string;
  specialty: string;
  schedule: Record<string, string>;
};

export type ClinicBranch = { code: string; name: string; address: string };

export type ClinicPayload = {
  clinic: { name: string; short_name: string; city: string; timezone: string; currency: string };
  branches: ClinicBranch[];
  practitioners: ClinicPractitioner[];
};

export function useClinicCatalog() {
  return useQuery({
    queryKey: ["clinic-catalog"],
    queryFn: () => apiFetch<ClinicPayload>("/clinic"),
    staleTime: 5 * 60_000,
  });
}

export function useAgenda({
  week,
  practitionerId,
  branch,
}: {
  week: string | null;
  practitionerId: string;
  branch: string;
}) {
  return useQuery({
    queryKey: ["agenda", week, practitionerId, branch],
    queryFn: () =>
      apiFetch<AgendaPayload>("/agenda", {
        query: { week, practitioner_id: practitionerId, branch: branch || undefined },
      }),
    enabled: Boolean(week),
  });
}
