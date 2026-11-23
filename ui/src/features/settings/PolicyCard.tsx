import { Card, CardHeader } from "@/components/Card";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/Table";
import { t } from "@/i18n/es-EC";

import { usePolicy } from "./queries";

/** Read-only policy tables: tools, approval rules and P0–P4 classification. */
export function PolicyCard() {
  const policy = usePolicy();

  return (
    <Card padding="lg">
      <CardHeader title={t("settings.policy.title")} />
      {policy.isError ? (
        <ErrorBanner onRetry={() => void policy.refetch()} />
      ) : policy.isLoading || !policy.data ? (
        <Skeleton lines={8} label={t("settings.loading")} />
      ) : (
        <div className="flex flex-col gap-5">
          <section>
            <h4 className="type-label mb-2 text-text-subtle">{t("settings.policy.tools")}</h4>
            <Table aria-label={t("settings.policy.tools")}>
              <THead>
                <TR>
                  <TH>{t("settings.policy.name")}</TH>
                  <TH>{t("settings.policy.purpose")}</TH>
                  <TH>{t("settings.policy.risk")}</TH>
                  <TH>{t("settings.policy.approval")}</TH>
                  <TH>{t("settings.policy.maxClass")}</TH>
                </TR>
              </THead>
              <TBody>
                {policy.data.tools.map((tool) => (
                  <TR key={tool.name}>
                    <TD className="type-mono">{tool.name}</TD>
                    <TD>{tool.purpose}</TD>
                    <TD>{tool.risk_es}</TD>
                    <TD>{tool.approval_rule ?? "—"}</TD>
                    <TD>{tool.max_result_class}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </section>

          <section>
            <h4 className="type-label mb-2 text-text-subtle">
              {t("settings.policy.approvalRules")}
            </h4>
            <Table aria-label={t("settings.policy.approvalRules")}>
              <THead>
                <TR>
                  <TH>{t("settings.policy.ruleCol")}</TH>
                  <TH>{t("settings.policy.description")}</TH>
                </TR>
              </THead>
              <TBody>
                {policy.data.approval_rules.map((rule) => (
                  <TR key={rule.rule}>
                    <TD className="type-mono">{rule.rule}</TD>
                    <TD>{rule.description}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </section>

          <section>
            <h4 className="type-label mb-2 text-text-subtle">
              {t("settings.policy.classification")}
            </h4>
            <Table aria-label={t("settings.policy.classification")}>
              <THead>
                <TR>
                  <TH>{t("settings.policy.level")}</TH>
                  <TH>{t("settings.policy.examples")}</TH>
                  <TH>{t("settings.policy.ruleCol")}</TH>
                </TR>
              </THead>
              <TBody>
                {policy.data.classification.map((row) => (
                  <TR key={row.level}>
                    <TD>{`${row.level} ${row.name}`}</TD>
                    <TD>{row.examples}</TD>
                    <TD>{row.rule}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </section>
        </div>
      )}
    </Card>
  );
}
