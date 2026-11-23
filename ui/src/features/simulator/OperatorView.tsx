import { Link } from "react-router";

import { Badge, StatusBadge } from "@/components/Badge";
import { Card, CardHeader } from "@/components/Card";
import { EmptyState } from "@/components/EmptyState";
import { Inbox } from "@/components/icons";
import { Volatile } from "@/components/Volatile";
import type { ConversationSummary } from "@/features/inbox/queries";
import { t } from "@/i18n/es-EC";

import type { SimulatorEvent } from "./useSimulatorChat";

function verificationBadge(conversation: ConversationSummary | null) {
  if (conversation?.verification.status === "verified") {
    return (
      <Badge tone="success">
        {t("inbox.verification.verified", { id: conversation.patient?.id ?? "" })}
      </Badge>
    );
  }
  if (conversation?.verification.status === "locked") {
    return <Badge tone="danger">{t("inbox.verification.locked")}</Badge>;
  }
  return <Badge tone="neutral">{t("inbox.verification.anonymous")}</Badge>;
}

function eventLabel(event: SimulatorEvent): string {
  if (event.type === "toolcall" && event.tool) {
    const decision =
      event.decision === "allow"
        ? t("inbox.event.allow")
        : event.decision === "approval"
          ? t("inbox.event.approval")
          : t("inbox.event.deny");
    return t("inbox.event.tool", { tool: event.tool, decision });
  }
  return event.type;
}

/** "Lo que ve el operador" mini panel (DESIGN §7). */
export function OperatorView({
  conversation,
  conversationId,
  events,
}: {
  conversation: ConversationSummary | null;
  conversationId: string | null;
  events: SimulatorEvent[];
}) {
  const recent = events.slice(-6).reverse();
  return (
    <Card className="flex flex-col gap-3">
      <CardHeader title={t("simulator.operator.title")} />
      {!conversationId || !conversation ? (
        <EmptyState icon={Inbox} title={t("simulator.operator.noConversation")} />
      ) : (
        <>
          <dl className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2">
              <dt className="type-caption text-text-subtle">
                {t("simulator.operator.status")}
              </dt>
              <dd>
                <StatusBadge status={conversation.status} />
              </dd>
            </div>
            <div className="flex items-center justify-between gap-2">
              <dt className="type-caption text-text-subtle">
                {t("simulator.operator.verification")}
              </dt>
              <dd>{verificationBadge(conversation)}</dd>
            </div>
            <div className="flex items-center justify-between gap-2">
              <dt className="type-caption text-text-subtle">
                {t("simulator.operator.conversation")}
              </dt>
              <dd>
                <Volatile className="font-mono type-caption text-text-muted">
                  {conversationId}
                </Volatile>
              </dd>
            </div>
          </dl>
          <section className="flex flex-col gap-1">
            <h4 className="type-label text-text-subtle">{t("simulator.operator.events")}</h4>
            {recent.length === 0 ? (
              <p className="type-small text-text-muted">{t("simulator.operator.noEvents")}</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {recent.map((event, index) => (
                  <li
                    key={`${event.type}-${index}`}
                    className="rounded bg-[var(--surface-2)] px-2 py-1 type-caption text-text-muted"
                  >
                    {eventLabel(event)}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <Link
            to={`/bandeja/${conversationId}`}
            className="type-small text-[var(--accent)] hover:underline"
          >
            {t("simulator.operator.open")}
          </Link>
        </>
      )}
    </Card>
  );
}
