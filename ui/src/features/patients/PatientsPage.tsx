import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { Button } from "@/components/Button";
import { CatalogLabel } from "@/components/CatalogLabel";
import { EmptyState } from "@/components/EmptyState";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Input } from "@/components/Input";
import { Skeleton } from "@/components/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/Table";
import { Users } from "@/components/icons";
import { t } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";
import { formatDayTime } from "@/lib/format";
import { useDebouncedValue, useListNavigation } from "@/lib/hooks";
import { cn } from "@/lib/cn";

import { PatientDrawer } from "./PatientDrawer";
import { usePatients } from "./queries";

/** Pacientes: searchable table plus the 480 px detail drawer (S62). */
export function PatientsPage() {
  const { patientId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [query, setQuery] = useState("");
  const [cursorStack, setCursorStack] = useState<string[]>([]);
  const debouncedQuery = useDebouncedValue(query, 250);
  const cursor = cursorStack[cursorStack.length - 1] ?? null;
  const patients = usePatients(debouncedQuery, cursor);
  const items = useMemo(() => patients.data?.items ?? [], [patients.data]);

  const { activeIndex } = useListNavigation({
    count: items.length,
    enabled: !patientId,
    onActivate: (index) => {
      const item = items[index];
      if (item) navigate(`/pacientes/${item.id}`);
    },
  });

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("pages.pacientes.title")}</h1>
        <div className="w-72">
          <Input
            label={t("patients.searchLabel")}
            placeholder={t("patients.searchPlaceholder")}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setCursorStack([]);
            }}
          />
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-6">
        {patients.isError ? <ErrorBanner onRetry={() => void patients.refetch()} /> : null}

        {patients.isLoading ? (
          <div className="rounded-[var(--radius-card)] border border-[var(--border)] p-4">
            <Skeleton lines={8} label={t("patients.loading")} />
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Users}
            title={debouncedQuery ? t("patients.noResults") : t("patients.emptyTitle")}
            description={debouncedQuery ? undefined : t("patients.emptyBody")}
          />
        ) : (
          <Table aria-label={t("pages.pacientes.title")}>
            <THead>
              <TR>
                <TH>{t("patients.col.id")}</TH>
                <TH>{t("patients.col.name")}</TH>
                <TH>{t("patients.col.cedula")}</TH>
                <TH>{t("patients.col.phone")}</TH>
                <TH>{t("patients.col.branch")}</TH>
                <TH>{t("patients.col.insurer")}</TH>
                <TH>{t("patients.col.next")}</TH>
                <TH numeric>{t("patients.col.count")}</TH>
              </TR>
            </THead>
            <TBody>
              {items.map((patient, index) => (
                <TR
                  key={patient.id}
                  data-active={activeIndex === index ? "true" : undefined}
                  tabIndex={0}
                  onClick={() => navigate(`/pacientes/${patient.id}`)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") navigate(`/pacientes/${patient.id}`);
                  }}
                  className={cn(activeIndex === index && "bg-[var(--accent-soft)]")}
                >
                  <TD className="type-mono text-text-muted">{patient.id}</TD>
                  <TD className="font-medium">{patient.full_name}</TD>
                  <TD className="type-mono">{patient.cedula}</TD>
                  <TD className="whitespace-nowrap">{patient.phone ?? "—"}</TD>
                  <TD>
                    <CatalogLabel
                      name={patient.preferred_branch_name}
                      code={patient.preferred_branch}
                    />
                  </TD>
                  <TD className="max-w-[180px]">{patient.insurer ?? "—"}</TD>
                  <TD className="whitespace-nowrap">
                    {patient.next_appointment
                      ? formatDayTime(patient.next_appointment.start_at)
                      : t("patients.nextNone")}
                  </TD>
                  <TD numeric>{patient.appointment_count ?? 0}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}

        <div className="flex items-center justify-end gap-2">
          <Button
            variant="secondary"
            size="sm"
            disabled={cursorStack.length === 0}
            onClick={() => setCursorStack((stack) => stack.slice(0, -1))}
          >
            {t("patients.previous")}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!patients.data?.next_cursor}
            onClick={() => setCursorStack((stack) => [...stack, patients.data?.next_cursor ?? ""])}
          >
            {t("patients.next")}
          </Button>
        </div>
      </div>

      <PatientDrawer
        patientId={patientId ?? null}
        open={Boolean(patientId)}
        onOpenChange={(open) => {
          if (!open) navigate("/pacientes");
        }}
        role={user?.role ?? "recepcion"}
      />
    </div>
  );
}
