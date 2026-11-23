import { TriangleExclamationPoint } from "./icons";

import { Button } from "./Button";
import { t } from "@/i18n/es-EC";

/** Inline error banner with an optional retry action (DESIGN §4). */
export function ErrorBanner({
  message,
  onRetry,
  retryLabel,
}: {
  message?: string;
  onRetry?: () => void;
  retryLabel?: string;
}) {
  return (
    <div
      role="alert"
      className="flex items-center justify-between gap-4 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--danger-soft)] px-4 py-3"
    >
      <div className="flex items-center gap-2 text-[var(--danger-fg)]">
        <TriangleExclamationPoint className="size-4" aria-hidden="true" />
        <p className="type-small">{message ?? t("error.title")}</p>
      </div>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          {retryLabel ?? t("common.retry")}
        </Button>
      ) : null}
    </div>
  );
}
