import { Badge } from "@/components/Badge";
import { Card } from "@/components/Card";
import { CircleCheck, CircleX, ShieldCheck } from "@/components/icons";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { formatNumber } from "@/lib/format";

import type { AuditVerify } from "./queries";

/** Chain status card: intact (success) or broken at a sequence number (danger). */
export function ChainStatusCard({
  verify,
  fallbackCount,
}: {
  verify: AuditVerify | undefined;
  fallbackCount: number;
}) {
  const broken = verify && !verify.ok;
  const count = verify?.count ?? fallbackCount;
  return (
    <Card className={broken ? "bg-[var(--danger-soft)]" : "bg-[var(--success-soft)]"}>
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {broken ? (
            <CircleX className="size-5 text-[var(--danger-fg)]" aria-hidden="true" />
          ) : verify ? (
            <CircleCheck className="size-5 text-[var(--success-fg)]" aria-hidden="true" />
          ) : (
            <ShieldCheck className="size-5 text-[var(--text-muted)]" aria-hidden="true" />
          )}
          <div className="flex flex-col gap-1">
            <p
              className={
                broken
                  ? "type-body font-medium text-[var(--danger-fg)]"
                  : "type-body font-medium text-[var(--success-fg)]"
              }
            >
              {broken ? (
                <Volatile>
                  {t("audit.chainBroken", { seq: verify.first_broken_seq ?? "?" })}
                </Volatile>
              ) : verify ? (
                <Volatile>{t("audit.chainOk", { count: formatNumber(count) })}</Volatile>
              ) : (
                t("audit.chainCount", { count: formatNumber(count) })
              )}
            </p>
            {broken && verify.reason ? (
              <p className="type-caption text-[var(--danger-fg)]">{verify.reason}</p>
            ) : null}
          </div>
        </div>
        <Badge tone={broken ? "danger" : verify ? "success" : "neutral"}>
          {t("audit.chainCount", { count: formatNumber(count) })}
        </Badge>
      </div>
    </Card>
  );
}
