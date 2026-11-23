import { useState } from "react";
import { useMutation } from "@tanstack/react-query";

import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { apiFetch } from "@/api/client";
import { t } from "@/i18n/es-EC";

import { useSeedData } from "./queries";

/** Demo data loading and the P0–P2 JSON export (DESIGN §5.7 › Datos). */
export function DataCard() {
  const seed = useSeedData();
  const [feedback, setFeedback] = useState<string | null>(null);
  const exportData = useMutation({
    mutationFn: () => apiFetch<Record<string, unknown>>("/settings/data/export", { method: "POST" }),
    onSuccess: (payload) => {
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "clinic-wa-export.json";
      anchor.click();
      URL.revokeObjectURL(url);
      setFeedback(t("settings.data.exported"));
    },
    onError: () => setFeedback(t("settings.data.error")),
  });

  const onSeed = () => {
    seed.mutate(undefined, {
      onSuccess: () => setFeedback(t("settings.data.seeded")),
      onError: () => setFeedback(t("settings.data.error")),
    });
  };

  return (
    <Card padding="lg">
      <CardHeader title={t("settings.data.title")} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={onSeed} loading={seed.isPending}>
          {seed.isPending ? t("settings.data.seeding") : t("settings.data.seed")}
        </Button>
        <Button
          variant="secondary"
          onClick={() => exportData.mutate()}
          loading={exportData.isPending}
        >
          {exportData.isPending ? t("settings.data.exporting") : t("settings.data.export")}
        </Button>
        <p className="type-small text-text-muted" role="status">
          {feedback ?? ""}
        </p>
      </div>
    </Card>
  );
}
