import { useState } from "react";
import { Link } from "react-router";

import { Badge, RiskBadge, StatusBadge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { CountdownRing } from "@/components/CountdownRing";
import { DecisionRibbon } from "@/components/DecisionRibbon";
import { EmptyState } from "@/components/EmptyState";
import { Inbox } from "@/components/icons";
import { ShortId } from "@/components/ShortId";
import { Textarea } from "@/components/Textarea";
import { Volatile } from "@/components/Volatile";
import type { ApprovalPayload } from "@/features/approvals/queries";
import { useApproveApproval, useRejectApproval } from "@/features/approvals/queries";
import { useServerNow } from "@/features/approvals/useServerNow";
import type { ConversationSummary } from "@/features/inbox/queries";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import type { TurnDecision } from "@/lib/decisions";
import { formatCountdown } from "@/lib/format";
import {
  approvalRuleLabel,
  guardrailLabel,
  policyDecisionLabel,
  toolDecisionLabel,
  toolLabel,
} from "@/lib/labels";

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
  switch (event.type) {
    case "toolcall":
      return t("simulator.operator.event.tool", {
        label: toolLabel(event.tool),
        decision: toolDecisionLabel(event.decision),
      });
    case "policydecision":
      if (event.decision === "guardrail") {
        return t("simulator.operator.event.guardrail", {
          detail: guardrailLabel(event.code ?? ""),
        });
      }
      return t("simulator.operator.event.policy", {
        detail: policyDecisionLabel(event.decision),
      });
    case "verification":
      return t("simulator.operator.event.verification", {
        status: event.verified
          ? t("decision.identity.verified")
          : event.locked
            ? t("decision.identity.locked")
            : t("decision.identity.pending"),
      });
    case "approvalrequested":
      return t("simulator.operator.event.approval", { label: toolLabel(event.tool) });
    case "message":
      return t("simulator.operator.event.message");
    case "handoff":
      return t("simulator.operator.event.handoff");
    case "error":
      return t("simulator.operator.event.error");
    default:
      return t("simulator.operator.event.unknown");
  }
}

function InlineApproval({
  approval,
  onDecided,
}: {
  approval: ApprovalPayload;
  onDecided?: () => void;
}) {
  const now = useServerNow();
  const approve = useApproveApproval();
  const reject = useRejectApproval();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState(false);
  const expires = approval.expires_at ? new Date(approval.expires_at).getTime() : now;
  const requested = approval.requested_at ? new Date(approval.requested_at).getTime() : expires;
  const total = Math.max(1, expires - requested);
  const remaining = Math.max(0, expires - now);
  const busy = approve.isPending || reject.isPending;
  const submitReject = () => {
    if (!reason.trim()) {
      setError(true);
      return;
    }
    reject.mutate({ id: approval.id, reason: reason.trim() }, { onSuccess: () => onDecided?.() });
  };
  return (
    <section
      data-testid="simulator-approval"
      className="flex flex-col gap-2 rounded-[var(--radius-card)] bg-[var(--warning-soft)] p-3"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="type-caption font-medium text-[var(--warning-fg)]">
            {t("simulator.operator.approval")}
          </span>
          <p className="type-small text-text">{approval.description}</p>
        </div>
        <RiskBadge risk={approval.risk} />
      </div>
      <p className="type-caption text-text-muted">{t("simulator.operator.approvalBody")}</p>
      <p className="type-caption text-text-muted">
        {approvalRuleLabel(approval.rule)} ·{" "}
        <span className="font-mono text-text-subtle">{approval.rule ?? "—"}</span>
      </p>
      <div className="flex items-center gap-2">
        <CountdownRing
          remaining={remaining}
          total={total}
          testId="simulator-countdown-ring"
        />
        <Volatile
          className={cn(
            "tabular type-mono text-text",
            remaining < 5 * 60 * 1000 && "text-[var(--danger)]",
          )}
        >
          {t("approvals.countdown", { countdown: formatCountdown(remaining) })}
        </Volatile>
      </div>
      {rejecting ? (
        <div className="flex flex-col gap-2">
          <Textarea
            label={t("simulator.operator.rejectReason")}
            value={reason}
            error={error ? t("simulator.operator.rejectRequired") : undefined}
            onChange={(event) => {
              setReason(event.target.value);
              if (event.target.value.trim()) setError(false);
            }}
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setRejecting(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={busy || !reason.trim()}
              loading={reject.isPending}
              onClick={submitReject}
            >
              {t("approvals.confirmReject")}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-end gap-2">
          {approve.isError || reject.isError ? (
            <p className="mr-auto type-caption text-[var(--danger)]">
              {t("simulator.operator.decisionError")}
            </p>
          ) : null}
          <Button variant="secondary" size="sm" disabled={busy} onClick={() => setRejecting(true)}>
            {t("simulator.operator.reject")}
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={busy}
            loading={approve.isPending}
            onClick={() => approve.mutate(approval.id, { onSuccess: () => onDecided?.() })}
          >
            {t("simulator.operator.approve")}
          </Button>
        </div>
      )}
    </section>
  );
}

/** "Lo que ve el operador" mini panel (DESIGN §7, T28). */
export function OperatorView({
  conversation,
  conversationId,
  events,
  decision,
  approval,
  onDecided,
}: {
  conversation: ConversationSummary | null;
  conversationId: string | null;
  events: SimulatorEvent[];
  decision: TurnDecision | null;
  approval: ApprovalPayload | null;
  onDecided?: () => void;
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
              <dt className="type-caption text-text-subtle">{t("simulator.operator.status")}</dt>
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
            <div className="flex min-w-0 items-center justify-between gap-2">
              <dt className="type-caption text-text-subtle">
                {t("simulator.operator.conversation")}
              </dt>
              <dd className="min-w-0">
                <Volatile className="block max-w-[180px]">
                  <ShortId value={conversationId} />
                </Volatile>
              </dd>
            </div>
          </dl>
          {approval ? <InlineApproval approval={approval} onDecided={onDecided} /> : null}
          {decision ? (
            <section className="flex flex-col gap-1">
              <h4 className="type-label text-text-subtle">{t("simulator.operator.decision")}</h4>
              <DecisionRibbon decision={decision} testId="operator-decision" />
            </section>
          ) : null}
          <section className="flex flex-col gap-1">
            <h4 className="type-label text-text-subtle">{t("simulator.operator.events")}</h4>
            {recent.length === 0 ? (
              <p className="type-small text-text-muted">{t("simulator.operator.eventsEmpty")}</p>
            ) : (
              <ul data-testid="operator-events" className="flex flex-col gap-1">
                {recent.map((event, index) => (
                  <li
                    key={`${event.type}-${index}`}
                    className="rounded bg-[var(--surface-2)] px-2 py-1 type-caption text-text-muted"
                  >
                    {eventLabel(event)}
                    {event.type === "toolcall" && event.rule ? (
                      <span className="ml-1 font-mono text-text-subtle">{event.rule}</span>
                    ) : null}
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
