import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import { useClinicCatalog, type ClinicPayload } from "@/api/queries";
import type { PatientAppointment } from "@/features/patients/queries";

export { useClinicCatalog };
export type { ClinicPayload };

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
