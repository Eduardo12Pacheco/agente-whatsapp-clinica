import { useEffect, useState } from "react";
import { Link } from "react-router";

import { Badge, RiskBadge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Textarea } from "@/components/Textarea";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { formatCountdown, formatRelative } from "@/lib/format";
import { cn } from "@/lib/cn";

import type { ApprovalPayload } from "./queries";
import { useApproveApproval, useRejectApproval } from "./queries";

const FIVE_MINUTES = 5 * 60 * 1000;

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
  const remaining = Math.max(0, expires - now);
  const urgent = remaining > 0 && remaining < FIVE_MINUTES;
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
              <p className="type-caption text-text-subtle">
                {t("approvals.rule", { rule: approval.rule })}
              </p>
            ) : null}
            <Volatile className="type-caption text-text-subtle">
              {t("approvals.requested", {
                relative: formatRelative(approval.requested_at, new Date(now)),
              })}
            </Volatile>
          </div>
          <div className="flex shrink-0 flex-col items-end gap-1">
            <Volatile
              className={cn(
                "type-mono tabular text-[var(--text)]",
                urgent && "text-[var(--warning)]",
              )}
            >
              {formatCountdown(remaining)}
            </Volatile>
            <span className="type-caption text-text-subtle">
              {t("approvals.expires", { countdown: formatCountdown(remaining) })}
            </span>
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
