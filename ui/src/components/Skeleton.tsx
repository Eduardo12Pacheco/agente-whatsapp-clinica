import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

/** Layout-matching loading placeholder (DESIGN §4). */
export function Skeleton({
  lines = 3,
  className,
  label,
}: {
  lines?: number;
  className?: string;
  label?: string;
}) {
  return (
    <div
      role="status"
      aria-label={label ?? t("skeleton.loading")}
      data-testid="skeleton"
      className={cn("flex flex-col gap-2", className)}
    >
      {Array.from({ length: lines }, (_, index) => (
        <div
          key={index}
          className="h-4 animate-pulse rounded bg-[var(--surface-2)]"
          style={{ width: `${Math.max(40, 100 - index * 12)}%` }}
        />
      ))}
    </div>
  );
}
