import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import type { ReactNode } from "react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { CatalogLabel } from "@/components/CatalogLabel";
import { Drawer } from "@/components/Drawer";
import { Ellipsis, Lock } from "@/components/icons";
import { Skeleton } from "@/components/Skeleton";
import { ErrorBanner } from "@/components/ErrorBanner";
import { t, type I18nKey } from "@/i18n/es-EC";
import { formatDate, formatDayTime } from "@/lib/format";
import type { UserPayload } from "@/api/queries";

import { EraseDialog } from "./EraseDialog";
import { usePatientClinical, usePatientDetail } from "./queries";

const APPOINTMENT_STATUS: Record<string, I18nKey> = {
  scheduled: "agenda.legend.scheduled",
  completed: "agenda.legend.completed",
  cancelled: "agenda.legend.cancelled",
  no_show: "agenda.legend.no_show",
};

function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="type-caption text-text-subtle">{label}</dt>
      <dd className="type-small text-text">{value || t("inbox.patient.none")}</dd>
    </div>
  );
}

/** 480 px patient drawer with contact, appointments, conversations and consent. */
export function PatientDrawer({
  patientId,
  open,
  onOpenChange,
  role,
}: {
  patientId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  role: UserPayload["role"];
}) {
  const detail = usePatientDetail(open ? patientId : null);
  const isClinician = role === "clinician";
  const clinical = usePatientClinical(open ? patientId : null, isClinician);
  const [eraseOpen, setEraseOpen] = useState(false);
  const navigate = useNavigate();
  const data = detail.data;
  const patient = data?.patient;
  const latestConversation = data?.conversations[0];

  return (
    <>
      <Drawer
        open={open}
        onOpenChange={onOpenChange}
        title={patientId ? t("patients.drawerTitle", { id: patientId }) : t("patients.col.name")}
        description={patient?.full_name}
        footer={
          <div className="flex w-full items-center justify-end gap-2">
            {latestConversation ? (
              <Link to={`/bandeja/${latestConversation.id}`}>
                <Button variant="secondary">{t("patients.openConversation")}</Button>
              </Link>
            ) : null}
            {role === "admin" && patientId ? (
              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <Button variant="ghost" aria-label={t("patients.more")}>
                    <Ellipsis className="size-4" aria-hidden="true" />
                  </Button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content
                    align="end"
                    sideOffset={4}
                    className="z-50 min-w-56 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-1 shadow-[var(--shadow-2)]"
                  >
                    <DropdownMenu.Item
                      className="cursor-pointer rounded px-3 py-2 type-small text-[var(--danger)] outline-none data-[highlighted]:bg-[var(--danger-soft)]"
                      onSelect={() => setEraseOpen(true)}
                    >
                      {t("patients.erase")}
                    </DropdownMenu.Item>
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>
            ) : null}
          </div>
        }
      >
        {detail.isError ? (
          <ErrorBanner onRetry={() => void detail.refetch()} />
        ) : detail.isLoading || !patient || !data ? (
          <Skeleton lines={10} label={t("common.loading")} />
        ) : (
          <div className="flex flex-col gap-6">
            <section className="flex flex-col gap-3">
              <h4 className="type-h3 text-text">{t("patients.section.contact")}</h4>
              <dl className="grid grid-cols-2 gap-3">
                <Field label={t("inbox.patient.name")} value={patient.full_name} />
                <Field label={t("inbox.patient.cedula")} value={patient.cedula} />
                <Field
                  label={t("inbox.patient.birth")}
                  value={patient.birth_date ? formatDate(patient.birth_date) : null}
                />
                <Field label={t("inbox.patient.phone")} value={patient.phone} />
                <Field label={t("inbox.patient.email")} value={patient.email} />
                <Field
                  label={t("inbox.patient.branch")}
                  value={
                    <CatalogLabel
                      name={patient.preferred_branch_name}
                      code={patient.preferred_branch}
                    />
                  }
                />
                <Field label={t("inbox.patient.insurer")} value={patient.insurer} />
              </dl>
            </section>

            <section className="flex flex-col gap-3">
              <h4 className="type-h3 text-text">{t("patients.section.appointments")}</h4>
              {detail.data.appointments.length === 0 ? (
                <p className="type-small text-text-muted">{t("patients.appointmentsEmpty")}</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.appointments.map((appointment) => (
                    <li
                      key={appointment.id}
                      className="flex items-center justify-between gap-3 rounded-[var(--radius-input)] border border-[var(--border)] p-3"
                    >
                      <div className="flex min-w-0 flex-col gap-0.5">
                        <span className="type-small font-medium text-text">
                          <CatalogLabel
                            name={appointment.service_name}
                            code={appointment.service_code}
                          />
                        </span>
                        <span className="flex min-w-0 flex-wrap items-baseline gap-x-1 type-caption text-text-muted">
                          <span>{formatDayTime(appointment.start_at)}</span>
                          <span aria-hidden="true">·</span>
                          <CatalogLabel
                            name={appointment.practitioner_name}
                            code={appointment.practitioner_id}
                          />
                        </span>
                      </div>
                      <Badge tone={appointment.status === "scheduled" ? "accent" : "neutral"}>
                        {t(APPOINTMENT_STATUS[appointment.status] ?? "agenda.legend.scheduled")}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="flex flex-col gap-3">
              <h4 className="type-h3 text-text">{t("patients.section.conversations")}</h4>
              {data.conversations.length === 0 ? (
                <p className="type-small text-text-muted">{t("patients.conversationsEmpty")}</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.conversations.map((conversation) => (
                    <li key={conversation.id}>
                      <Link
                        to={`/bandeja/${conversation.id}`}
                        className="flex items-center justify-between gap-3 rounded-[var(--radius-input)] border border-[var(--border)] p-3 type-small text-text hover:bg-[var(--surface-2)]"
                      >
                        <span>{conversation.last_message_preview ?? conversation.id}</span>
                        <span className="type-caption text-text-muted">
                          {conversation.last_activity_at || conversation.created_at
                            ? formatDayTime(
                                conversation.last_activity_at ?? conversation.created_at ?? "",
                              )
                            : ""}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="flex flex-col gap-2">
              <h4 className="type-h3 text-text">{t("patients.section.consent")}</h4>
              {data.consent.lopdp_at ? (
                <>
                  <p className="type-small text-text">
                    {t("patients.consentAt", {
                      date: formatDate(data.consent.lopdp_at),
                    })}
                  </p>
                  <p className="type-caption text-text-subtle">
                    {t("patients.consentVersion", {
                      version: data.consent.text_version ?? "—",
                    })}
                  </p>
                </>
              ) : (
                <p className="type-small text-text-muted">{t("patients.consentNone")}</p>
              )}
            </section>

            {isClinician ? (
              <section className="flex flex-col gap-2 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface-2)] p-4">
                <h4 className="flex items-center gap-2 type-h3 text-text">
                  <Lock className="size-4" aria-hidden="true" />
                  {t("patients.clinical")}
                </h4>
                <p className="type-caption text-text-muted">{t("inbox.patient.clinicalLock")}</p>
                {clinical.isLoading ? (
                  <Skeleton lines={4} />
                ) : clinical.data ? (
                  <dl className="grid grid-cols-1 gap-2">
                    <Field
                      label={t("patients.clinical.allergies")}
                      value={clinical.data.allergies}
                    />
                    <Field
                      label={t("patients.clinical.diagnosis")}
                      value={clinical.data.last_diagnosis}
                    />
                    <Field
                      label={t("patients.clinical.plan")}
                      value={clinical.data.treatment_plan}
                    />
                  </dl>
                ) : (
                  <p className="type-small text-text-muted">{t("patients.clinicalUnavailable")}</p>
                )}
              </section>
            ) : null}
          </div>
        )}
      </Drawer>

      {patientId ? (
        <EraseDialog
          patientId={patientId}
          open={eraseOpen}
          onOpenChange={setEraseOpen}
          onErased={() => {
            setEraseOpen(false);
            onOpenChange(false);
            navigate("/pacientes");
          }}
        />
      ) : null}
    </>
  );
}
