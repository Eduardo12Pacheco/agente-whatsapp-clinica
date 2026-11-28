import type { ReactNode } from "react";

import { Mic } from "./icons";
import { Volatile } from "./Volatile";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

export type ChatBubbleVariant = "patient" | "agent" | "operator";

/** Chat bubble: patient left, agent/operator right, max 72 % of the pane. */
export function ChatBubble({
  variant,
  author,
  time,
  voice,
  below,
  children,
}: {
  variant: ChatBubbleVariant;
  author?: string;
  time?: string;
  voice?: boolean;
  below?: ReactNode;
  children: ReactNode;
}) {
  const alignment = variant === "patient" ? "items-start" : "items-end";
  const tone =
    variant === "patient"
      ? "bg-[var(--surface-2)] text-text"
      : variant === "agent"
        ? "bg-[var(--accent-soft)] text-text"
        : "bg-[var(--info-soft)] text-text";
  const caption =
    variant === "agent"
      ? t("chat.agent")
      : variant === "operator"
        ? (author ?? t("chat.operator"))
        : null;
  return (
    <div className={cn("flex flex-col gap-1", alignment)} data-variant={variant}>
      {caption ? <span className="type-caption text-text-subtle">{caption}</span> : null}
      <div className={cn("max-w-[72%] rounded-[var(--radius-card)] px-3 py-2 type-body", tone)}>
        {voice ? (
          <span className="mb-1 inline-flex items-center gap-1 type-caption text-text-muted">
            <Mic className="size-3" aria-hidden="true" />
            {t("chat.voice")}
          </span>
        ) : null}
        <div className="whitespace-pre-wrap break-words">{children}</div>
      </div>
      {time ? (
        <Volatile as="span" className="type-caption text-text-subtle">
          {time}
        </Volatile>
      ) : null}
      {below ? <div className="w-full max-w-[72%]">{below}</div> : null}
    </div>
  );
}
