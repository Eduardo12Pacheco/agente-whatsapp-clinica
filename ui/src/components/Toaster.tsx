import * as ToastPrimitive from "@radix-ui/react-toast";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { t } from "@/i18n/es-EC";

type ToastMessage = { id: number; text: string };

type ToastContextValue = { show: (text: string) => void };

const ToastContext = createContext<ToastContextValue | null>(null);

/** Bottom-right toasts, 4 s, at most 3 stacked (DESIGN §4). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ToastMessage[]>([]);

  const show = useCallback((text: string) => {
    setMessages((current) => {
      const next = [...current, { id: Date.now() + Math.random(), text }];
      return next.slice(-3);
    });
  }, []);

  const value = useMemo(() => ({ show }), [show]);

  return (
    <ToastContext.Provider value={value}>
      <ToastPrimitive.Provider duration={4000} swipeDirection="right">
        {children}
        {messages.map((message) => (
          <ToastPrimitive.Root
            key={message.id}
            onOpenChange={(open) => {
              if (!open) setMessages((current) => current.filter((item) => item.id !== message.id));
            }}
            className="rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-3 type-small text-text shadow-[var(--shadow-2)]"
          >
            <ToastPrimitive.Description>{message.text}</ToastPrimitive.Description>
            <ToastPrimitive.Close
              aria-label={t("common.dismiss")}
              className="mt-2 type-caption text-text-muted"
            >
              {t("common.dismiss")}
            </ToastPrimitive.Close>
          </ToastPrimitive.Root>
        ))}
        <ToastPrimitive.Viewport className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2 outline-none" />
      </ToastPrimitive.Provider>
    </ToastContext.Provider>
  );
}

/** Access the toast queue. */
export function useToast(): ToastContextValue {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast must be used inside ToastProvider");
  return value;
}
