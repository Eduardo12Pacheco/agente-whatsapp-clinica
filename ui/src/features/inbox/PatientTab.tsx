import type { ReactNode } from "react";

import { Card, CardHeader } from "@/components/Card";
import { CatalogLabel } from "@/components/CatalogLabel";
import { EmptyState } from "@/components/EmptyState";
import { Info, Lock, ShieldCheck, UserRound } from "@/components/icons";
import { Skeleton } from "@/components/Skeleton";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { formatDate, formatDayTime } from "@/lib/format";

import { useClinicalRecord, type ConversationDetail } from "./queries";

type Field = { label: string; value: ReactNode };

function FieldList({ fields }: { fields: Field[] }) {
  return (
    <dl className="grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-2">
      {fields.map((field) => (
        <div key={field.label} className="contents">
          <dt className="type-small text-text-muted">{field.label}</dt>
          <dd
            className="truncate type-small text-text"
            title={typeof field.value === "string" ? field.value : undefined}
          >
            {field.value || t("inbox.patient.none")}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function ClinicalCard({ patientId }: { patientId: string }) {
  const clinical = useClinicalRecord(patientId, true);
  return (
    <Card className="border-[var(--danger)]/40">
      <CardHeader
        title={
          <span className="inline-flex items-center gap-2">
            <Lock className="size-4 text-[var(--danger)]" aria-hidden="true" />
            {t("inbox.patient.clinical")}
          </span>
        }
      />
      <p className="mb-3 rounded-[var(--radius-input)] bg-[var(--danger-soft)] px-2 py-1.5 type-caption text-[var(--danger-fg)]">
        {t("inbox.patient.clinicalLock")}
      </p>
      {clinical.isLoading ? (
        <Skeleton lines={4} label={t("common.loading")} />
      ) : clinical.data ? (
        <FieldList
          fields={[
            { label: "P3", value: clinical.data.allergies },
            { label: "P3", value: clinical.data.treatment_plan },
            { label: "P3", value: clinical.data.notes },
            { label: "P3", value: clinical.data.last_diagnosis },
          ]}
        />
      ) : (
        <p className="type-small text-text-muted">{t("inbox.patient.noClinical")}</p>
      )}
    </Card>
  );
}

/** Paciente tab: P0-P2 projection plus the clinician-only P3 card. */
export function PatientTab({
  conversation,
  role,
}: {
  conversation: ConversationDetail;
  role: string;
}) {
  const patient = conversation.patient;
  if (!patient) {
    return (
      <EmptyState
        icon={UserRound}
        title={t("inbox.patient.none")}
        description={t("inbox.selectBody")}
      />
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {conversation.verification.status === "verified" ? (
        <p className="flex items-start gap-2 rounded-[var(--radius-input)] bg-[var(--success-soft)] px-2 py-1.5 type-caption text-[var(--success-fg)]">
          <ShieldCheck className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          {t("inbox.patient.identityVerified")}
        </p>
      ) : conversation.phone_match?.matches ? (
        <p className="flex items-start gap-2 rounded-[var(--radius-input)] bg-[var(--info-soft)] px-2 py-1.5 type-caption text-[var(--info-fg)]">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          {t("inbox.patient.phoneMatch", { id: conversation.phone_match.patient_id })}
        </p>
      ) : null}
      <Card>
        <CardHeader title={t("inbox.patient.contact")} />
        <FieldList
          fields={[
            { label: t("inbox.patient.name"), value: patient.full_name },
            { label: t("inbox.patient.cedula"), value: patient.cedula },
            {
              label: t("inbox.patient.birth"),
              value: patient.birth_date ? formatDate(patient.birth_date) : null,
            },
            { label: t("inbox.patient.phone"), value: patient.phone },
            { label: t("inbox.patient.email"), value: patient.email },
            {
              label: t("inbox.patient.branch"),
              value: (
                <CatalogLabel
                  name={patient.preferred_branch_name}
                  code={patient.preferred_branch}
                />
              ),
            },
            { label: t("inbox.patient.insurer"), value: patient.insurer },
            {
              label: t("inbox.patient.consent"),
              value: patient.consent_lopdp_at ? formatDate(patient.consent_lopdp_at) : null,
            },
          ]}
        />
      </Card>
      <Card>
        <CardHeader title={t("inbox.patient.upcoming")} />
        {conversation.appointments.length === 0 ? (
          <p className="type-small text-text-muted">{t("inbox.patient.noUpcoming")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {conversation.appointments.map((appointment) => (
              <li key={appointment.id} className="flex flex-col gap-0.5">
                <Volatile className="type-small font-medium text-text">
                  {formatDayTime(appointment.start_at)}
                </Volatile>
                <span className="flex min-w-0 flex-wrap items-baseline gap-x-1 type-caption text-text-muted">
                  <CatalogLabel name={appointment.service_name} code={appointment.service_code} />
                  <span aria-hidden="true">·</span>
                  <CatalogLabel
                    name={appointment.practitioner_name}
                    code={appointment.practitioner_id}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {role === "clinician" ? <ClinicalCard patientId={patient.id} /> : null}
    </div>
  );
}
