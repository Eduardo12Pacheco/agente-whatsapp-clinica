import { t, type I18nKey } from "@/i18n/es-EC";

/** Route placeholder: only the screen title shows until its task lands (T16). */
export function PlaceholderPage({ titleKey }: { titleKey: I18nKey }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center border-b border-[var(--border)] px-6">
        <h1 className="type-h1 text-text">{t(titleKey)}</h1>
      </header>
      <div className="flex flex-1 items-center justify-center p-6">
        <p className="type-small text-text-muted">{t("pages.placeholder")}</p>
      </div>
    </div>
  );
}
