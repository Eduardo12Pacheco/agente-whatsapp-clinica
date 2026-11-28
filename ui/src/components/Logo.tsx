import { t } from "@/i18n/es-EC";

/**
 * Canonical suite logo (DESIGN §9): the filled ceibo leaf copied verbatim from
 * the suite reference. Accent fill keeps it visible in light and dark; never an
 * <img> and never a tinted tile behind it.
 */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      role="img"
      aria-label={t("app.logoAlt")}
      className="shrink-0"
    >
      <path
        d="M16 3c5 5 10 7 10 13 0 6-4.7 10-10 13C11.7 26 7 22 7 16 7 10 11 8 16 3Z"
        fill="var(--accent)"
      />
      <path
        d="M16 7v15M16 13l5-3M16 17l-5-3"
        fill="none"
        stroke="var(--accent-fg)"
        strokeWidth={1.5}
        strokeLinecap="round"
      />
    </svg>
  );
}
