import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

import { t } from "@/i18n/es-EC";

export type DrawerProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
};

/** Right-hand 480 px drawer (DESIGN §4). Esc and the overlay close it. */
export function Drawer({ open, onOpenChange, title, description, children, footer }: DrawerProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40 data-[state=open]:animate-in" />
        <DialogPrimitive.Content
          className="fixed inset-y-0 right-0 z-50 flex w-[480px] max-w-full flex-col border-l border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-2)] focus:outline-none"
          data-testid="drawer"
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
              aria-label={t("drawer.close")}
              className="rounded p-1 text-text-muted hover:bg-[var(--surface-2)]"
            >
              <X className="size-5" aria-hidden="true" />
            </DialogPrimitive.Close>
          </div>
          <div className="flex-1 overflow-y-auto p-4">{children}</div>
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
