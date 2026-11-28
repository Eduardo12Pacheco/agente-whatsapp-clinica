import { useEffect, useState } from "react";
import { Link } from "react-router";

import { Badge, RiskBadge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Textarea } from "@/components/Textarea";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatCountdown, formatRelative } from "@/lib/format";
import { approvalRuleLabel } from "@/lib/labels";

import type { ApprovalPayload } from "./queries";
import { useApproveApproval, useRejectApproval } from "./queries";

const FIVE_MINUTES = 5 * 60 * 1000;
const RING_SIZE = 36;
const RING_STROKE = 3;

function CountdownRing({ remaining, total }: { remaining: number; total: number }) {
  const radius = (RING_SIZE - RING_STROKE) / 2;
  const circumference = 2 * Math.PI * radius;
  const ratio = total > 0 ? Math.max(0, Math.min(1, remaining / total)) : 0;
  const urgent = remaining > 0 && remaining < FIVE_MINUTES;
  return (
    <svg
      width={RING_SIZE}
      height={RING_SIZE}
      viewBox={`0 0 ${RING_SIZE} ${RING_SIZE}`}
      data-testid="approval-countdown-ring"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle
        cx={RING_SIZE / 2}
        cy={RING_SIZE / 2}
        r={radius}
        fill="none"
        stroke="var(--surface-2)"
        strokeWidth={RING_STROKE}
      />
      <circle
        cx={RING_SIZE / 2}
        cy={RING_SIZE / 2}
        r={radius}
        fill="none"
        stroke={urgent ? "var(--danger)" : "var(--accent)"}
        strokeWidth={RING_STROKE}
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - ratio)}
        transform={`rotate(-90 ${RING_SIZE / 2} ${RING_SIZE / 2})`}
      />
    </svg>
  );
}

export type ApprovalCardProps = {
  approval: ApprovalPayload;
  patientName: string | null;
  verified: boolean;
  now: number;
  active?: boolean;
  onRefetch?: () => void;
};

/** Pending approval card with countdown and approve/reject actions (DESIGN §5.3). */
export function ApprovalCard({
  approval,
  patientName,
  verified,
  now,
  active = false,
  onRefetch,
}: ApprovalCardProps) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState(false);
  const approve = useApproveApproval();
  const reject = useRejectApproval();
  const expires = approval.expires_at ? new Date(approval.expires_at).getTime() : 0;
  const requested = approval.requested_at ? new Date(approval.requested_at).getTime() : expires;
  const total = Math.max(1, expires - requested);
  const remaining = Math.max(0, expires - now);
  const busy = approve.isPending || reject.isPending;

  useEffect(() => {
    if (remaining === 0) onRefetch?.();
  }, [remaining, onRefetch]);

  const submitReject = () => {
    if (!reason.trim()) {
      setError(true);
      return;
    }
    setError(false);
    reject.mutate(
      { id: approval.id, reason: reason.trim() },
      { onSuccess: () => setRejecting(false) },
    );
  };

  return (
    <div data-active={active ? "true" : undefined} data-testid="approval-card">
      <Card className={cn(active && "ring-2 ring-[var(--accent)]")}>
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <RiskBadge risk={approval.risk} />
              <h3 className="type-h3 text-text">{approval.description}</h3>
            </div>
            <div className="flex flex-wrap items-center gap-2 type-small text-text-muted">
              <span>{patientName ?? approval.patient_id ?? "—"}</span>
              <Badge tone={verified ? "success" : "neutral"}>
                {verified ? t("badge.verified") : t("badge.unverified")}
              </Badge>
              <Link
                to={`/bandeja/${approval.conversation_id}`}
                className="font-medium text-[var(--accent)] underline"
              >
                {t("approvals.openConversation")}
              </Link>
            </div>
            {approval.rule ? (
              <p className="flex flex-wrap items-center gap-1.5 type-caption text-text-subtle">
                <span>{t("approvals.ruleLabel", { label: approvalRuleLabel(approval.rule) })}</span>
                <span className="font-mono text-text-subtle">{approval.rule}</span>
              </p>
            ) : null}
            <Volatile className="type-caption text-text-subtle">
              {t("approvals.requested", {
                relative: formatRelative(approval.requested_at, new Date(now)),
              })}
            </Volatile>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <CountdownRing remaining={remaining} total={total} />
            <Volatile
              className={cn(
                "type-mono tabular text-[var(--text)]",
                remaining > 0 && remaining < FIVE_MINUTES && "text-[var(--danger)]",
              )}
              title={t("approvals.countdown", { countdown: formatCountdown(remaining) })}
            >
              {formatCountdown(remaining)}
            </Volatile>
          </div>
        </div>

        {rejecting ? (
          <div className="mt-4 flex flex-col gap-3 border-t border-[var(--border)] pt-4">
            <Textarea
              label={t("approvals.reason")}
              placeholder={t("approvals.reasonPlaceholder")}
              value={reason}
              error={error ? t("approvals.reasonRequired") : undefined}
              onChange={(event) => {
                setReason(event.target.value);
                if (event.target.value.trim()) setError(false);
              }}
            />
            <div className="flex justify-end gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={busy}
                onClick={() => {
                  setRejecting(false);
                  setError(false);
                }}
              >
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
          <div className="mt-4 flex items-center justify-end gap-2 border-t border-[var(--border)] pt-4">
            {reject.isError || approve.isError ? (
              <p className="mr-auto type-caption text-[var(--danger)]">
                {t("approvals.errorDecide")}
              </p>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => setRejecting(true)}
            >
              {t("approvals.reject")}
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={approve.isPending}
              disabled={busy}
              onClick={() => approve.mutate(approval.id)}
            >
              {t("approvals.approve")}
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}
