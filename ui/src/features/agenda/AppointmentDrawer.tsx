import { Link } from "react-router";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Drawer } from "@/components/Drawer";
import { ShortId } from "@/components/ShortId";
import { Tooltip } from "@/components/Tooltip";
import { t, type I18nKey } from "@/i18n/es-EC";
import { formatDate, formatTime } from "@/lib/format";
import type { PatientAppointment } from "@/features/patients/queries";

const STATUS_LABEL: Record<string, I18nKey> = {
  scheduled: "agenda.legend.scheduled",
  completed: "agenda.legend.completed",
  cancelled: "agenda.legend.cancelled",
  no_show: "agenda.legend.no_show",
};

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="type-caption text-text-subtle">{label}</dt>
      <dd className="type-small text-text">{value}</dd>
    </div>
  );
}

/** Appointment detail drawer opened from the week grid (S63). */
export function AppointmentDrawer({
  appointment,
  open,
  onOpenChange,
}: {
  appointment: PatientAppointment | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={
        appointment ? (
          <span className="inline-flex items-center gap-1.5">
            {t("agenda.drawerTitleLabel")}
            <ShortId value={appointment.id} />
          </span>
        ) : (
          t("pages.agenda.title")
        )
      }
      description={
        appointment
          ? `${formatDate(appointment.start_at)} · ${formatTime(appointment.start_at)}`
          : undefined
      }
      footer={
        appointment ? (
          appointment.created_conversation_id ? (
            <Link to={`/bandeja/${appointment.created_conversation_id}`}>
              <Button variant="primary">{t("agenda.drawer.openConversation")}</Button>
            </Link>
          ) : (
            <Tooltip label={t("agenda.drawer.noConversation")}>
              <span tabIndex={0}>
                <Button variant="secondary" disabled>
                  {t("agenda.drawer.openConversation")}
                </Button>
              </span>
            </Tooltip>
          )
        ) : null
      }
    >
      {appointment ? (
        <dl className="grid grid-cols-2 gap-4">
          <Field
            label={t("agenda.drawer.service")}
            value={appointment.service_name ?? appointment.service_code}
          />
          <Field
            label={t("agenda.drawer.practitioner")}
            value={appointment.practitioner_name ?? appointment.practitioner_id}
          />
          <Field
            label={t("agenda.drawer.branch")}
            value={appointment.branch_name ?? appointment.branch_code}
          />
          <Field
            label={t("agenda.drawer.patient")}
            value={appointment.patient_name ?? appointment.patient_id}
          />
          <div className="flex flex-col gap-0.5">
            <dt className="type-caption text-text-subtle">{t("agenda.drawer.status")}</dt>
            <dd className="flex items-center gap-2">
              <Badge tone={appointment.status === "scheduled" ? "accent" : "neutral"}>
                {t(STATUS_LABEL[appointment.status] ?? "agenda.legend.scheduled")}
              </Badge>
              {appointment.confirmed_at ? (
                <Badge tone="success">{t("agenda.drawer.confirmed")}</Badge>
              ) : null}
            </dd>
          </div>
        </dl>
      ) : null}
    </Drawer>
  );
}
