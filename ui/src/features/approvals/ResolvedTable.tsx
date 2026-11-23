import { Badge } from "@/components/Badge";
import { Table, TBody, TD, TH, THead, TR, TableEmpty } from "@/components/Table";
import { t, type I18nKey } from "@/i18n/es-EC";
import { formatDayTime } from "@/lib/format";

import type { ApprovalPayload, ApprovalStatus } from "./queries";

const DECISION_KEY: Record<ApprovalStatus, I18nKey> = {
  pending: "approvals.pending",
  approved: "approvals.decision.approved",
  rejected: "approvals.decision.rejected",
  expired: "approvals.decision.expired",
};

/** Resolved approvals history table (DESIGN §5.3). */
export function ResolvedTable({ items }: { items: ApprovalPayload[] }) {
  return (
    <Table aria-label={t("approvals.resolved")}>
      <THead>
        <TR>
          <TH>{t("approvals.resolved.time")}</TH>
          <TH>{t("approvals.resolved.action")}</TH>
          <TH>{t("approvals.resolved.decision")}</TH>
          <TH>{t("approvals.resolved.by")}</TH>
          <TH>{t("approvals.resolved.reason")}</TH>
        </TR>
      </THead>
      <TBody>
        {items.length === 0 ? (
          <TableEmpty colSpan={5} message={t("approvals.resolvedEmpty")} />
        ) : (
          items.map((item) => (
            <TR key={item.id}>
              <TD className="whitespace-nowrap">
                {(item.decided_at ?? item.requested_at)
                  ? formatDayTime(item.decided_at ?? item.requested_at ?? "")
                  : "—"}
              </TD>
              <TD className="max-w-[360px]">{item.description}</TD>
              <TD>
                <Badge
                  tone={
                    item.status === "approved"
                      ? "success"
                      : item.status === "rejected"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {t(DECISION_KEY[item.status])}
                </Badge>
              </TD>
              <TD>{item.decided_by ?? "—"}</TD>
              <TD className="max-w-[240px]">{item.reason ?? "—"}</TD>
            </TR>
          ))
        )}
      </TBody>
    </Table>
  );
}
