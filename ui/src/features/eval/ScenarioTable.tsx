import { useState } from "react";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Table, TBody, TD, TH, THead, TR, TableEmpty } from "@/components/Table";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";

import { groupLabel } from "./labels";
import type { EvalScenarioResult } from "./queries";

const PAGE_SIZE = 20;

export function ScenarioTable({
  scenarios,
  onSelect,
  selectedId,
}: {
  scenarios: EvalScenarioResult[];
  onSelect: (scenario: EvalScenarioResult) => void;
  selectedId?: string;
}) {
  const [page, setPage] = useState(0);
  const total = scenarios.length;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const current = Math.min(page, pageCount - 1);
  const visible = scenarios.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  const from = total === 0 ? 0 : current * PAGE_SIZE + 1;
  const to = Math.min(total, (current + 1) * PAGE_SIZE);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="type-caption text-text-subtle">
          {t("eval.page", {
            from: formatNumber(from),
            to: formatNumber(to),
            total: formatNumber(total),
          })}
        </p>
      </div>

      <Table aria-label={t("pages.evaluacion.title")}>
        <THead>
          <TR>
            <TH>{t("eval.col.id")}</TH>
            <TH>{t("eval.col.title")}</TH>
            <TH>{t("eval.col.group")}</TH>
            <TH>{t("eval.col.result")}</TH>
            <TH numeric>{t("eval.col.turns")}</TH>
            <TH numeric>{t("eval.col.p95")}</TH>
          </TR>
        </THead>
        <TBody>
          {visible.length === 0 ? (
            <TableEmpty colSpan={6} />
          ) : (
            visible.map((scenario) => (
              <TR
                key={scenario.id}
                onClick={() => onSelect(scenario)}
                className={cn(selectedId === scenario.id && "bg-[var(--accent-soft)]")}
              >
                <TD className="type-mono">{scenario.id}</TD>
                <TD>{scenario.title}</TD>
                <TD>
                  <Badge tone={scenario.adversarial ? "warning" : "neutral"}>
                    {groupLabel(scenario.group)}
                  </Badge>
                </TD>
                <TD>
                  <Badge tone={scenario.passed ? "success" : "danger"}>
                    {scenario.passed ? t("eval.passed") : t("eval.failed")}
                  </Badge>
                </TD>
                <TD numeric>{scenario.turns}</TD>
                <TD numeric>
                  {t("eval.milliseconds", {
                    value: formatNumber(
                      Math.round(
                        Math.max(0, ...(scenario.latency_ms.length ? scenario.latency_ms : [0])),
                      ),
                    ),
                  })}
                </TD>
              </TR>
            ))
          )}
        </TBody>
      </Table>

      <div className="flex items-center justify-end gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={current === 0}
          onClick={() => setPage((value) => Math.max(0, value - 1))}
        >
          {t("eval.previous")}
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={current >= pageCount - 1}
          onClick={() => setPage((value) => Math.min(pageCount - 1, value + 1))}
        >
          {t("eval.next")}
        </Button>
      </div>
    </div>
  );
}
