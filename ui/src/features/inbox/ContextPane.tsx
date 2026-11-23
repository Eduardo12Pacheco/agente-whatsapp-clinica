import { Tabs } from "@/components/Tabs";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

import { AgentTab } from "./AgentTab";
import { PatientTab } from "./PatientTab";
import type { ConversationDetail } from "./queries";
import { TicketTab } from "./TicketTab";

/** 340 px context pane with the Paciente, Agente and Ticket tabs (DESIGN §5.2). */
export function ContextPane({
  conversation,
  role,
  className,
}: {
  conversation: ConversationDetail;
  role: string;
  className?: string;
}) {
  return (
    <aside
      aria-label={t("inbox.context.title")}
      className={cn(
        "flex min-h-0 w-[340px] shrink-0 flex-col border-l border-[var(--border)] bg-[var(--surface)]",
        className,
      )}
    >
      <Tabs
        className="h-full"
        defaultValue="patient"
        items={[
          {
            value: "patient",
            label: t("inbox.tab.patient"),
            content: <PatientTab conversation={conversation} role={role} />,
          },
          {
            value: "agent",
            label: t("inbox.tab.agent"),
            content: <AgentTab conversation={conversation} enabled />,
          },
          {
            value: "ticket",
            label: t("inbox.tab.ticket"),
            content: <TicketTab conversation={conversation} />,
          },
        ]}
      />
    </aside>
  );
}
