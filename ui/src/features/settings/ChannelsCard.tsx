import { useState } from "react";

import { Badge } from "@/components/Badge";
import { Button } from "@/components/Button";
import { Card, CardHeader } from "@/components/Card";
import { Smartphone } from "@/components/icons";
import { t, webjsRiskVersion } from "@/i18n/es-EC";

import {
  useLinkWebjs,
  useUnlinkWebjs,
  useWebjsStatus,
  type SettingsPayload,
} from "./queries";
import { WhatsAppLinkDialogs } from "./WhatsAppLinkDialogs";

const STATE_KEYS: Record<string, Parameters<typeof t>[0]> = {
  starting: "settings.channels.state.starting",
  qr: "settings.channels.state.qr",
  authenticated: "settings.channels.state.authenticated",
  ready: "settings.channels.state.ready",
  stopped: "settings.channels.state.stopped",
  disconnected: "settings.channels.state.disconnected",
  unavailable: "settings.channels.state.unavailable",
  disabled: "settings.channels.disabled",
};

/** Channel status and the S40 WhatsApp link/unlink flow. */
export function ChannelsCard({ settings }: { settings: SettingsPayload }) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [unlinkFeedback, setUnlinkFeedback] = useState<string | null>(null);
  const status = useWebjsStatus(settings.channels.webjs.enabled);
  const link = useLinkWebjs();
  const unlink = useUnlinkWebjs();
  const webjsState = status.data?.state ?? settings.channels.webjs.state;
  const connected = webjsState === "ready";

  const onUnlink = () => {
    unlink.mutate(undefined, {
      onSuccess: () => setUnlinkFeedback(t("settings.channels.unlinked")),
      onError: () => setUnlinkFeedback(t("settings.channels.unlinkError")),
    });
  };

  return (
    <Card padding="lg">
      <CardHeader title={t("settings.channels.title")} />

      <div className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3 rounded-[var(--radius-card)] border border-[var(--border)] p-3">
          <div className="flex items-center gap-2">
            <Smartphone className="size-4 text-[var(--accent)]" aria-hidden="true" />
            <span className="type-small font-medium text-text">
              {t("settings.channels.simulator")}
            </span>
          </div>
          <Badge tone="success">{t("settings.channels.active")}</Badge>
        </div>

        <div className="flex flex-col gap-3 rounded-[var(--radius-card)] border border-[var(--border)] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="type-small font-medium text-text">
              {t("settings.channels.webjs")}
            </span>
            <div className="flex items-center gap-2">
              <Badge tone={connected ? "success" : webjsState === "disabled" ? "neutral" : "warning"}>
                {t(STATE_KEYS[webjsState] ?? "settings.channels.state.unavailable")}
              </Badge>
              <Badge tone={status.data?.sidecar_reachable ? "success" : "neutral"}>
                {status.data?.sidecar_reachable
                  ? t("settings.channels.reachable")
                  : t("settings.channels.unreachable")}
              </Badge>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {connected ? (
              <Button variant="secondary" onClick={onUnlink} loading={unlink.isPending}>
                {unlink.isPending ? t("settings.channels.unlinking") : t("settings.channels.unlink")}
              </Button>
            ) : (
              <Button
                variant="primary"
                onClick={() => setDialogOpen(true)}
                disabled={!settings.channels.webjs.enabled}
              >
                {t("settings.channels.link")}
              </Button>
            )}
            <p className="type-caption text-text-subtle" role="status">
              {unlinkFeedback ?? ""}
            </p>
          </div>
        </div>
      </div>

      <WhatsAppLinkDialogs
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        status={status.data}
        linking={link.isPending}
        error={link.isError}
        onConfirm={() => link.mutateAsync(webjsRiskVersion)}
      />
    </Card>
  );
}
