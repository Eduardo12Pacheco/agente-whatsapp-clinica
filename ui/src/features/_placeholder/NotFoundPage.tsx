import { Link } from "react-router";

import { House } from "@/components/icons";

import { t } from "@/i18n/es-EC";

/** 404 screen rendered inside the authenticated shell. */
export function NotFoundPage() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <House className="size-12 text-[var(--text-subtle)]" aria-hidden="true" strokeWidth={1.5} />
      <h1 className="type-h1 text-text">{t("error.notFoundTitle")}</h1>
      <p className="type-small text-text-muted">{t("error.notFoundBody")}</p>
      <Link to="/bandeja" className="type-small font-medium text-[var(--accent)] underline">
        {t("error.backHome")}
      </Link>
    </div>
  );
}
