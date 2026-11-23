import type { LucideIcon } from "./icons";

import { cn } from "@/lib/cn";

/** Empty state: 48 px icon + one sentence + one primary action (DESIGN §4). */
export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon: LucideIcon;
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-3 px-6 py-12 text-center",
        className,
      )}
    >
      <Icon className="size-12 text-[var(--text-subtle)]" aria-hidden="true" strokeWidth={1.5} />
      <p className="type-body font-medium text-text">{title}</p>
      {description ? <p className="type-small text-text-muted">{description}</p> : null}
      {action}
    </div>
  );
}
