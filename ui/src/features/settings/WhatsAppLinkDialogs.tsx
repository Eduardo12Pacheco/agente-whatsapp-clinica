import { useState } from "react";

import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { QrCode } from "@/components/icons";
import { t, webjsRiskText, webjsRiskVersion } from "@/i18n/es-EC";

import type { ChannelStatus } from "./queries";

const STATE_KEYS: Record<string, Parameters<typeof t>[0]> = {
  starting: "settings.channels.state.starting",
  qr: "settings.channels.state.qr",
  authenticated: "settings.channels.state.authenticated",
  ready: "settings.channels.state.ready",
  stopped: "settings.channels.state.stopped",
  disconnected: "settings.channels.state.disconnected",
  unavailable: "settings.channels.state.unavailable",
};

/** S40 link flow: risk acknowledgement dialog, then the QR/ready dialog. */
export function WhatsAppLinkDialogs({
  open,
  onOpenChange,
  status,
  onConfirm,
  linking,
  error,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  status: ChannelStatus | undefined;
  onConfirm: () => Promise<unknown>;
  linking: boolean;
  error: boolean;
}) {
  const [step, setStep] = useState<"confirm" | "qr">("confirm");
  const [acknowledged, setAcknowledged] = useState(false);

  const close = (next: boolean) => {
    if (!next) {
      setStep("confirm");
      setAcknowledged(false);
    }
    onOpenChange(next);
  };

  const state = status?.state ?? "starting";
  const stateLabel = t(STATE_KEYS[state] ?? "settings.channels.state.starting");
  const connected = state === "ready";

  const confirm = () => {
    void onConfirm()
      .then(() => setStep("qr"))
      .catch(() => undefined);
  };

  return (
    <>
      <Dialog
        open={open && step === "confirm"}
        onOpenChange={close}
        title={t("settings.link.title")}
        footer={
          <>
            <Button variant="secondary" onClick={() => close(false)}>
              {t("settings.link.cancel")}
            </Button>
            <Button
              variant="primary"
              disabled={!acknowledged}
              loading={linking}
              onClick={confirm}
            >
              {t("settings.link.continue")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <h4 className="type-h3 text-text">{t("settings.link.riskTitle")}</h4>
          <p className="type-small text-text-muted">{webjsRiskText}</p>
          <label className="flex items-start gap-2 type-small text-text">
            <input
              type="checkbox"
              className="mt-1 size-4 accent-[var(--accent)]"
              checked={acknowledged}
              onChange={(event) => setAcknowledged(event.target.checked)}
            />
            <span>{t("settings.link.checkbox")}</span>
          </label>
          <span className="type-caption text-text-subtle">{webjsRiskVersion}</span>
          {error ? <p className="type-small text-[var(--danger)]">{t("settings.link.error")}</p> : null}
        </div>
      </Dialog>

      <Dialog
        open={open && step === "qr"}
        onOpenChange={close}
        title={connected ? t("settings.link.connected") : t("settings.link.qrTitle")}
        footer={
          <Button variant="secondary" onClick={() => close(false)}>
            {t("settings.link.close")}
          </Button>
        }
      >
        <div className="flex flex-col items-center gap-3 text-center">
          {state === "qr" && status?.qr_data_url ? (
            <img
              src={status.qr_data_url}
              alt={t("settings.link.qrTitle")}
              width={280}
              height={280}
              className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-2"
            />
          ) : (
            <div className="flex size-[280px] items-center justify-center rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface-2)]">
              <QrCode className="size-12 text-[var(--text-subtle)]" aria-hidden="true" />
            </div>
          )}
          <p className="type-small text-text-muted">
            {connected
              ? t("settings.link.connected")
              : state === "qr"
                ? t("settings.link.qrHint")
                : state === "authenticated"
                  ? t("settings.link.authenticating")
                  : state === "starting"
                    ? t("settings.link.starting")
                    : t("settings.link.waiting")}
          </p>
          <p className="type-caption text-text-subtle">
            {stateLabel} · {t("settings.link.phone")}
          </p>
          {error ? <p className="type-small text-[var(--danger)]">{t("settings.link.error")}</p> : null}
        </div>
      </Dialog>
    </>
  );
}
