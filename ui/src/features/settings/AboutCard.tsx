import { useQuery } from "@tanstack/react-query";

import { Card, CardHeader } from "@/components/Card";
import { apiFetch } from "@/api/client";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";

import type { SettingsPayload } from "./queries";

type Health = { status: string; version: string };

function Row({
  label,
  value,
  volatile = false,
}: {
  label: string;
  value: string;
  volatile?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-[var(--border)] py-1.5 last:border-0">
      <span className="type-small text-text-muted">{label}</span>
      {volatile ? (
        <Volatile className="type-mono type-small text-text">{value}</Volatile>
      ) : (
        <span className="type-mono type-small text-text">{value}</span>
      )}
    </div>
  );
}

/** Version, build, Python, data dir and licence (DESIGN §5.7 › Acerca de). */
export function AboutCard({ about }: { about?: SettingsPayload["about"] }) {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => apiFetch<Health>("/health"),
    enabled: !about,
    staleTime: 60_000,
  });
  const version = about?.version ?? health.data?.version ?? "—";

  return (
    <Card padding="lg">
      <CardHeader title={t("settings.about.title")} subtitle={t("settings.about.description")} />
      <div className="flex flex-col">
        <Row label={t("settings.about.version")} value={version} />
        <Row label={t("settings.about.build")} value={version} />
        {about ? <Row label={t("settings.about.python")} value={about.python} /> : null}
        {about ? <Row label={t("settings.about.dataDir")} value={about.data_dir} volatile /> : null}
        <Row label={t("settings.about.license")} value={t("settings.about.licenseValue")} />
      </div>
    </Card>
  );
}
