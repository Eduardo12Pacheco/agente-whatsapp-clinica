import type { ReactNode, Ref } from "react";

import { cn } from "@/lib/cn";

/** Pane with a mandatory 56 px header and content that scrolls inside (DESIGN §6). */
export function Pane({
  title,
  actions,
  children,
  className,
  headerClassName,
  footer,
  contentRef,
  contentTestId,
  "aria-label": ariaLabel,
}: {
  title: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  headerClassName?: string;
  footer?: ReactNode;
  contentRef?: Ref<HTMLDivElement>;
  contentTestId?: string;
  "aria-label"?: string;
}) {
  return (
    <section
      aria-label={ariaLabel}
      data-pane="true"
      className={cn(
        "flex min-h-0 min-w-0 flex-col border-[var(--border)] bg-[var(--surface)]",
        className,
      )}
    >
      <header
        className={cn(
          "flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] px-4",
          headerClassName,
        )}
      >
        <div className="flex min-w-0 items-center gap-2 type-h3 text-text">{title}</div>
        {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
      </header>
      <div
        ref={contentRef}
        data-testid={contentTestId}
        tabIndex={0}
        className="min-h-0 flex-1 overflow-y-auto"
      >
        {children}
      </div>
      {footer ? <div className="shrink-0">{footer}</div> : null}
    </section>
  );
}
