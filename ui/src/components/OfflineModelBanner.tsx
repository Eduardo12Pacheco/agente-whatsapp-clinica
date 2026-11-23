import { Link } from "react-router";

import { TriangleExclamationPoint } from "./icons";

import { t } from "@/i18n/es-EC";

/** Warning banner shown when the configured model is unreachable (DESIGN §4). */
export function OfflineModelBanner() {
  return (
    <div
      role="status"
      className="flex items-center justify-between gap-4 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--warning-soft)] px-4 py-3"
    >
      <div className="flex items-center gap-2 text-[var(--warning-fg)]">
        <TriangleExclamationPoint className="size-4" aria-hidden="true" />
        <div>
          <p className="type-small font-medium">{t("error.offlineTitle")}</p>
          <p className="type-caption">{t("error.offlineBody")}</p>
        </div>
      </div>
      <Link to="/ajustes" className="type-small font-medium text-[var(--accent)] underline">
        {t("error.offlineLink")}
      </Link>
    </div>
  );
}
