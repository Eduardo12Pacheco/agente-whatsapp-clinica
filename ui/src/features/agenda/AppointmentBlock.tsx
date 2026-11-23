import { Badge } from "@/components/Badge";
import { t, type I18nKey } from "@/i18n/es-EC";
import { formatDate, formatTime } from "@/lib/format";
import { cn } from "@/lib/cn";

import type { PatientAppointment } from "@/features/patients/queries";
import { blockGeometry } from "./weekMath";

const STATUS_LABEL: Record<string, I18nKey> = {
  scheduled: "agenda.legend.scheduled",
  completed: "agenda.legend.completed",
  cancelled: "agenda.legend.cancelled",
  no_show: "agenda.legend.no_show",
};

const STATUS_CLASS: Record<string, string> = {
  scheduled: "border-l-[var(--accent)] bg-[var(--accent-soft)]",
  completed: "border-l-[var(--success)] bg-[var(--success-soft)]",
  cancelled: "border-l-[var(--danger)] bg-[var(--danger-soft)]",
  no_show: "border-l-[var(--warning)] bg-[var(--warning-soft)]",
};

/** One absolutely positioned agenda block (button, chronological tab order). */
export function AppointmentBlock({
  appointment,
  lane,
  lanes,
  onOpen,
}: {
  appointment: PatientAppointment;
  lane: number;
  lanes: number;
  onOpen: (appointment: PatientAppointment) => void;
}) {
  const geometry = blockGeometry(appointment.start_at, appointment.end_at);
  const width = lanes > 1 ? `calc((100% - 8px) / ${lanes})` : "calc(100% - 8px)";
  const left = lanes > 1 ? `calc(${lane} * ((100% - 8px) / ${lanes}))` : "4px";
  const label = t("agenda.appointmentAria", {
    service: appointment.service_name ?? appointment.service_code,
    practitioner: appointment.practitioner_name ?? appointment.practitioner_id,
    patient: appointment.patient_name ?? appointment.patient_id,
    date: formatDate(appointment.start_at),
    time: formatTime(appointment.start_at),
  });

  return (
    <button
      type="button"
      title={label}
      onClick={() => onOpen(appointment)}
      style={{ top: geometry.top, height: geometry.height, width, left }}
      className={cn(
        "absolute overflow-hidden rounded-[var(--radius-input)] border border-[var(--border)] border-l-4 px-2 py-1 text-left shadow-[var(--shadow-1)] transition-colors hover:brightness-[0.98] focus-visible:shadow-[var(--focus-ring)]",
        STATUS_CLASS[appointment.status] ?? STATUS_CLASS.scheduled,
      )}
    >
      <span className="block truncate type-caption font-medium text-text">
        {appointment.service_code} · {appointment.patient_name ?? appointment.patient_id}
      </span>
      <span className="block type-caption text-text-muted">
        {formatTime(appointment.start_at)}–{formatTime(appointment.end_at)}
      </span>
      <Badge tone={appointment.status === "scheduled" ? "accent" : "neutral"} className="mt-1">
        {t(STATUS_LABEL[appointment.status] ?? "agenda.legend.scheduled")}
      </Badge>
    </button>
  );
}
