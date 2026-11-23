import { useState } from "react";

import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { useClock } from "@/api/queries";
import { t } from "@/i18n/es-EC";
import { formatDayTime } from "@/lib/format";

import { useAdvanceClock, useResetClock } from "./queries";

/** Demo/frozen clock controls (only shown when the clock is adjustable). */
export function DemoClockCard({ admin }: { admin: boolean }) {
  const clock = useClock();
  const advance = useAdvanceClock();
  const reset = useResetClock();
  const [feedback, setFeedback] = useState<string | null>(null);

  if (clock.isLoading || (clock.data && clock.data.mode === "system")) return null;

  const mode = clock.data?.mode ?? "demo";
  const run = (promise: Promise<unknown>) => {
    promise
      .then(() => setFeedback(t("settings.clock.advanced")))
      .catch(() => setFeedback(t("settings.clock.error")));
  };

  return (
    <Card padding="lg">
      <CardHeader title={t("settings.clock.title")} />
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <p className="type-label text-text-subtle">{t("settings.clock.now")}</p>
          <p className="tabular type-h2 text-text">
            {clock.data?.now ? formatDayTime(clock.data.now) : "—"}
          </p>
          <p className="type-caption text-text-muted">
            {t("settings.clock.mode")}: {t(`clock.mode.${mode}`)}
          </p>
        </div>
        {admin ? (
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              onClick={() => run(advance.mutateAsync(60))}
              loading={advance.isPending}
            >
              {t("settings.clock.advanceHour")}
            </Button>
            <Button
              variant="secondary"
              onClick={() => run(advance.mutateAsync(24 * 60))}
              loading={advance.isPending}
            >
              {t("settings.clock.advanceDay")}
            </Button>
            <Button variant="secondary" onClick={() => run(reset.mutateAsync())} loading={reset.isPending}>
              {t("settings.clock.reset")}
            </Button>
          </div>
        ) : (
          <p className="type-caption text-text-subtle">{t("settings.clock.readOnly")}</p>
        )}
      </div>
      <p className="mt-2 type-caption text-text-muted" role="status">
        {feedback ?? ""}
      </p>
    </Card>
  );
}
