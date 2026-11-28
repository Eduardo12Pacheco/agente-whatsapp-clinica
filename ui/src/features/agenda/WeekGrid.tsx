import { Button } from "@/components/Button";
import { Badge } from "@/components/Badge";
import { DAYS_SHORT, t, MONTHS_SHORT } from "@/i18n/es-EC";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/cn";

import type { PatientAppointment } from "@/features/patients/queries";
import type { AgendaPayload } from "./queries";
import { AppointmentBlock } from "./AppointmentBlock";
import { HOUR_HEIGHT, OPENING_HOUR, clinicDateKey, closingHour, laneLayout } from "./weekMath";

const TOTAL_HEIGHT = (19 - OPENING_HOUR) * HOUR_HEIGHT;

function dayLabel(date: string): string {
  const [, month, day] = date.split("-").map(Number);
  return `${day} ${MONTHS_SHORT[(month ?? 1) - 1] ?? ""}`;
}

/** Read-only week grid with hours gutter, non-working shading and blocks (S63). */
export function WeekGrid({
  data,
  practitionerId,
  branch,
  nowIso,
  onOpen,
  onToday,
}: {
  data: AgendaPayload;
  practitionerId: string;
  branch: string;
  nowIso?: string;
  onOpen: (appointment: PatientAppointment) => void;
  onToday: () => void;
}) {
  const days = data.days.slice(0, 6);
  const working = new Map(
    data.working
      .filter((item) => item.practitioner_id === practitionerId)
      .map((item) => [item.weekday, item.branch]),
  );
  const todayKey = nowIso ? clinicDateKey(nowIso) : null;
  const blocks = data.appointments;
  const lanes = laneLayout(
    blocks.map((appointment) => ({
      id: appointment.id,
      startAt: appointment.start_at,
      endAt: appointment.end_at,
    })),
  );
  const hours = Array.from({ length: 11 }, (_, index) => OPENING_HOUR + index);

  return (
    <div className="min-w-[860px] overflow-hidden rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)]">
      <div className="grid grid-cols-[64px_repeat(6,minmax(0,1fr))] border-b border-[var(--border)]">
        <div className="h-14 border-r border-[var(--border)]" />
        {days.map((day) => {
          const holiday = data.holidays.includes(day.date);
          const works = working.has(day.weekday);
          const isToday = todayKey === day.date;
          return (
            <div
              key={day.date}
              data-testid={`day-header-${day.date}`}
              title={formatDate(`${day.date}T12:00:00-05:00`)}
              className={cn(
                "flex h-14 flex-col items-center justify-center gap-0.5 overflow-hidden border-r border-[var(--border)] px-1",
                isToday && "bg-[var(--accent-soft)]",
              )}
            >
              <span className="whitespace-nowrap type-caption font-medium uppercase tracking-[0.04em] text-text-muted">
                {DAYS_SHORT[day.weekday] ?? ""} {dayLabel(day.date)}
              </span>
              {holiday ? (
                <Badge tone="danger">{t("agenda.holiday")}</Badge>
              ) : !works ? (
                <Badge tone="neutral">{t("agenda.closed")}</Badge>
              ) : null}
            </div>
          );
        })}
      </div>

      <div
        className="relative grid grid-cols-[64px_repeat(6,minmax(0,1fr))]"
        style={{ height: TOTAL_HEIGHT }}
      >
        <div className="relative border-r border-[var(--border)]">
          {hours.map((hour) => (
            <div
              key={hour}
              className="absolute right-2 -translate-y-1/2 type-caption tabular text-text-subtle"
              style={{ top: (hour - OPENING_HOUR) * HOUR_HEIGHT }}
            >
              {String(hour).padStart(2, "0")}:00
            </div>
          ))}
        </div>

        {days.map((day) => {
          const holiday = data.holidays.includes(day.date);
          const workingBranch = working.get(day.weekday);
          const works = workingBranch !== undefined && (!branch || workingBranch === branch);
          const close = closingHour(day.weekday);
          const dayAppointments = blocks.filter(
            (appointment) => clinicDateKey(appointment.start_at) === day.date,
          );
          return (
            <div key={day.date} className="relative border-r border-[var(--border)]">
              {hours.map((hour) => (
                <div
                  key={hour}
                  className="absolute inset-x-0 border-t border-[var(--border)] opacity-60"
                  style={{ top: (hour - OPENING_HOUR) * HOUR_HEIGHT }}
                />
              ))}
              {holiday || !works || close === 0 ? (
                <div
                  className="absolute inset-0 bg-[var(--surface-2)]"
                  data-testid={`closed-${day.date}`}
                />
              ) : close < 19 ? (
                <div
                  className="absolute inset-x-0 bottom-0 bg-[var(--surface-2)]"
                  style={{ top: (close - OPENING_HOUR) * HOUR_HEIGHT }}
                  data-testid={`closed-${day.date}`}
                />
              ) : null}

              {dayAppointments.map((appointment) => {
                const lane = lanes[appointment.id] ?? { lane: 0, lanes: 1 };
                return (
                  <AppointmentBlock
                    key={appointment.id}
                    appointment={appointment}
                    lane={lane.lane}
                    lanes={lane.lanes}
                    onOpen={onOpen}
                  />
                );
              })}
            </div>
          );
        })}

        {blocks.length === 0 ? (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="pointer-events-auto flex flex-col items-center gap-3 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-6 shadow-[var(--shadow-2)]">
              <p className="type-body font-medium text-text">{t("agenda.empty")}</p>
              <Button variant="primary" size="sm" onClick={onToday}>
                {t("agenda.emptyAction")}
              </Button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
