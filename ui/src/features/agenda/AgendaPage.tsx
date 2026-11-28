import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { IconButton } from "@/components/IconButton";
import { ChevronLeft, ChevronRight } from "@/components/icons";
import { Select } from "@/components/Select";
import { Skeleton } from "@/components/Skeleton";
import { ErrorBanner } from "@/components/ErrorBanner";
import { t } from "@/i18n/es-EC";
import { useClock } from "@/api/queries";
import { formatWeekRange } from "@/lib/format";
import type { PatientAppointment } from "@/features/patients/queries";

import { AppointmentDrawer } from "./AppointmentDrawer";
import { WeekGrid } from "./WeekGrid";
import { useAgenda, useClinicCatalog } from "./queries";
import { addDays, mondayOf, weekDates } from "./weekMath";

const ALL_BRANCHES = "all";

/** Agenda: read-only practitioner week view with shading and a drawer (S63). */
export function AgendaPage() {
  const [params, setParams] = useSearchParams();
  const clock = useClock();
  const catalog = useClinicCatalog();
  const [practitionerId, setPractitionerId] = useState("D01");
  const [branch, setBranch] = useState(ALL_BRANCHES);
  const [selected, setSelected] = useState<PatientAppointment | null>(null);

  const defaultWeek = clock.data?.now ? mondayOf(clock.data.now) : null;
  const week = params.get("week") ?? defaultWeek;
  const branchFilter = branch === ALL_BRANCHES ? "" : branch;
  const agenda = useAgenda({ week, practitionerId, branch: branchFilter });
  const data = agenda.data;

  const practitionerOptions = useMemo(
    () =>
      (catalog.data?.practitioners ?? []).map((item) => ({
        value: item.id,
        label: `${item.id} · ${item.name}`,
      })),
    [catalog.data],
  );
  const branchOptions = useMemo(
    () => [
      { value: ALL_BRANCHES, label: t("agenda.allBranches") },
      ...(catalog.data?.branches ?? []).map((item) => ({
        value: item.code,
        label: `${item.code} · ${item.name}`,
      })),
    ],
    [catalog.data],
  );

  const goToWeek = (value: string) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.set("week", value);
      return next;
    });
  };

  const resetWeek = () => {
    if (defaultWeek) goToWeek(defaultWeek);
  };

  const range =
    week && data
      ? {
          start: new Date(`${week}T12:00:00-05:00`),
          end: new Date(`${addDays(week, 6)}T12:00:00-05:00`),
        }
      : null;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <div className="flex items-center gap-3">
          <h1 className="type-h1 text-text">{t("pages.agenda.title")}</h1>
          {range ? (
            <span className="type-small tabular text-text-muted">
              {formatWeekRange(range.start, range.end)}
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <IconButton
            label={t("agenda.previousWeek")}
            onClick={() => week && goToWeek(addDays(week, -7))}
            disabled={!week}
          >
            <ChevronLeft className="size-4" aria-hidden="true" />
          </IconButton>
          <Button variant="ghost" size="sm" onClick={resetWeek} disabled={!defaultWeek}>
            {t("agenda.today")}
          </Button>
          <IconButton
            label={t("agenda.nextWeek")}
            onClick={() => week && goToWeek(addDays(week, 7))}
            disabled={!week}
          >
            <ChevronRight className="size-4" aria-hidden="true" />
          </IconButton>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-auto p-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <Select
              label={t("agenda.practitioner")}
              value={practitionerId}
              options={practitionerOptions}
              onValueChange={setPractitionerId}
              className="w-64"
            />
            <Select
              label={t("agenda.branch")}
              value={branch}
              options={branchOptions}
              onValueChange={setBranch}
              className="w-56"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent">{t("agenda.legend.scheduled")}</Badge>
            <Badge tone="success">{t("agenda.legend.completed")}</Badge>
            <Badge tone="danger">{t("agenda.legend.cancelled")}</Badge>
            <Badge tone="warning">{t("agenda.legend.no_show")}</Badge>
          </div>
        </div>

        {agenda.isError ? <ErrorBanner onRetry={() => void agenda.refetch()} /> : null}

        {agenda.isLoading || !data || !week ? (
          <div className="rounded-[var(--radius-card)] border border-[var(--border)] p-4">
            <Skeleton lines={12} label={t("agenda.loading")} />
          </div>
        ) : (
          <WeekGrid
            data={data}
            practitionerId={practitionerId}
            branch={branchFilter}
            nowIso={clock.data?.now}
            onOpen={setSelected}
            onToday={resetWeek}
          />
        )}
      </div>

      <AppointmentDrawer
        appointment={selected}
        open={Boolean(selected)}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      />
    </div>
  );
}

/** Re-exported for tests that assert the visible days of a week. */
export const visibleWeekDates = weekDates;
