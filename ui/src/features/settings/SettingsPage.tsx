import { Card, CardHeader } from "@/components/Card";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Skeleton } from "@/components/Skeleton";
import { t } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";

import { AboutCard } from "./AboutCard";
import { ChannelsCard } from "./ChannelsCard";
import { DataCard } from "./DataCard";
import { DemoClockCard } from "./DemoClockCard";
import { ModelCard } from "./ModelCard";
import { PolicyCard } from "./PolicyCard";
import { useSettings } from "./queries";
import { UsersCard } from "./UsersCard";

function RestrictedCard({ title }: { title: string }) {
  return (
    <Card padding="lg">
      <CardHeader title={title} />
      <div className="flex flex-col gap-1">
        <p className="type-body font-medium text-text-muted">{t("settings.restricted")}</p>
        <p className="type-small text-text-subtle">{t("settings.restrictedBody")}</p>
      </div>
    </Card>
  );
}

/** Ajustes: model, channels/link flow, clock, policy, data, users and about (S67). */
export function SettingsPage() {
  const { user } = useAuth();
  const admin = user?.role === "admin";
  const settings = useSettings(admin);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t("pages.ajustes.title")}</h1>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto p-6">
        <div className="mx-auto flex w-full max-w-[880px] flex-col gap-6">
          {admin ? (
            settings.isError ? (
              <ErrorBanner onRetry={() => void settings.refetch()} />
            ) : settings.isLoading || !settings.data ? (
              <div className="rounded-[var(--radius-card)] border border-[var(--border)] p-4">
                <Skeleton lines={10} label={t("settings.loading")} />
              </div>
            ) : (
              <>
                <ModelCard settings={settings.data} />
                <ChannelsCard settings={settings.data} />
                <DemoClockCard admin />
                <PolicyCard />
                <DataCard />
                <UsersCard />
                <AboutCard about={settings.data.about} />
              </>
            )
          ) : (
            <>
              <RestrictedCard title={t("settings.model.title")} />
              <RestrictedCard title={t("settings.channels.title")} />
              <DemoClockCard admin={false} />
              <PolicyCard />
              <RestrictedCard title={t("settings.data.title")} />
              <RestrictedCard title={t("settings.users.title")} />
              <AboutCard />
            </>
          )}
          <p className="pb-2 type-caption text-text-subtle">{t("app.footer")}</p>
        </div>
      </div>
    </div>
  );
}
