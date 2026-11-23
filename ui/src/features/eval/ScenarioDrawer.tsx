import { Badge } from "@/components/Badge";
import { Drawer } from "@/components/Drawer";
import { t } from "@/i18n/es-EC";
import { formatNumber } from "@/lib/format";

import type { EvalScenarioResult } from "./queries";

/** Scenario detail: result, failures, replies, tools and approvals (S66). */
export function ScenarioDrawer({
  scenario,
  open,
  onOpenChange,
}: {
  scenario: EvalScenarioResult | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={scenario ? t("eval.drawerTitle", { id: scenario.id }) : ""}
      description={scenario?.title}
    >
      {scenario ? (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={scenario.passed ? "success" : "danger"}>
              {scenario.passed ? t("eval.passed") : t("eval.failed")}
            </Badge>
            <Badge tone={scenario.adversarial ? "warning" : "neutral"}>
              {scenario.adversarial ? t("eval.adversarial") : t("eval.regular")}
            </Badge>
            <span className="type-caption text-text-muted">{scenario.group}</span>
          </div>

          <section>
            <h4 className="type-label mb-2 text-text-subtle">{t("eval.failures")}</h4>
            {scenario.failures.length === 0 ? (
              <p className="type-small text-text-muted">{t("eval.noFailures")}</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {scenario.failures.map((failure) => (
                  <li key={failure} className="type-small text-[var(--danger)]">
                    {failure}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h4 className="type-label mb-2 text-text-subtle">{t("eval.replies")}</h4>
            <div className="flex flex-col gap-2">
              {scenario.replies.map((reply, index) => (
                <p
                  key={`${index}-${reply.slice(0, 8)}`}
                  className="rounded-[var(--radius-card)] bg-[var(--surface-2)] p-3 type-small text-text"
                >
                  {reply}
                </p>
              ))}
            </div>
          </section>

          <section>
            <h4 className="type-label mb-2 text-text-subtle">{t("eval.toolCalls")}</h4>
            <p className="type-mono type-small text-text">
              {scenario.tool_calls.length > 0 ? scenario.tool_calls.join(", ") : "—"}
            </p>
          </section>

          <section className="grid grid-cols-2 gap-3">
            <div>
              <h4 className="type-label mb-2 text-text-subtle">{t("eval.approvals")}</h4>
              <p className="type-small text-text">
                {t("eval.approvalsValue", {
                  requested: formatNumber(scenario.approvals.requested),
                  decided: scenario.approvals.decided ?? "—",
                })}
              </p>
            </div>
            <div>
              <h4 className="type-label mb-2 text-text-subtle">{t("eval.latency")}</h4>
              <p className="type-small tabular text-text">
                {t("eval.milliseconds", {
                  value: formatNumber(
                    Math.round(
                      Math.max(0, ...(scenario.latency_ms.length ? scenario.latency_ms : [0])),
                    ),
                  ),
                })}
              </p>
            </div>
          </section>
        </div>
      ) : null}
    </Drawer>
  );
}
