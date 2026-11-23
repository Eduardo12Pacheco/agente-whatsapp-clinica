import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

export type DialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: string;
  children?: ReactNode;
  footer?: ReactNode;
  className?: string;
};

/** Centered dialog capped at 560 px (DESIGN §4). */
export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  className,
}: DialogProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <DialogPrimitive.Content
          className={cn(
            "fixed left-1/2 top-1/2 z-50 w-[560px] max-w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 rounded-[var(--radius-dialog)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-2)] focus:outline-none",
            className,
          )}
          data-testid="dialog"
        >
          <div className="flex items-start justify-between gap-4 border-b border-[var(--border)] p-4">
            <div className="flex flex-col gap-1">
              <DialogPrimitive.Title className="type-h2 text-text">{title}</DialogPrimitive.Title>
              {description ? (
                <DialogPrimitive.Description className="type-small text-text-muted">
                  {description}
                </DialogPrimitive.Description>
              ) : null}
            </div>
            <DialogPrimitive.Close
              aria-label={t("dialog.close")}
              className="rounded p-1 text-text-muted hover:bg-[var(--surface-2)]"
            >
              <X className="size-5" aria-hidden="true" />
            </DialogPrimitive.Close>
          </div>
          {children ? <div className="p-4">{children}</div> : null}
          {footer ? (
            <div className="flex justify-end gap-2 border-t border-[var(--border)] p-4">
              {footer}
            </div>
          ) : null}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
