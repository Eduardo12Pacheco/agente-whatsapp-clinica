import { useEffect, useRef } from "react";

import logoMark from "@/assets/logo-mark.svg";
import { Composer } from "@/components/Composer";
import { BadgeCheck, Mic } from "@/components/icons";
import { Volatile } from "@/components/Volatile";
import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";
import { formatTime } from "@/lib/format";

import { AttachmentMenu } from "./AttachmentMenu";
import type { MediaPresets, PhoneMessage } from "./useSimulatorChat";

/** Patient-side WhatsApp-like phone: 390×780, own token palette (DESIGN §7). */
export function PhoneFrame({
  messages,
  presets,
  sending,
  quickReplies,
  onSend,
  onQuickReply,
  onAttach,
  disabled,
}: {
  messages: PhoneMessage[];
  presets?: MediaPresets;
  sending: boolean;
  quickReplies: string[];
  onSend: (text: string) => void;
  onQuickReply: (value: string) => void;
  onAttach: (kind: string, presetId: string) => void;
  disabled?: boolean;
}) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, sending]);

  return (
    <section
      aria-label={t("simulator.title")}
      data-testid="phone-frame"
      className="mx-auto flex h-[780px] w-[390px] shrink-0 flex-col overflow-hidden rounded-[var(--radius-dialog)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-2)]"
    >
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-[var(--border)] bg-[var(--surface)] px-3">
        <img src={logoMark} alt="" aria-hidden="true" className="size-8" />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="flex items-center gap-1 truncate type-small font-semibold text-text">
            {t("app.name")}
            <BadgeCheck className="size-4 text-[var(--accent)]" aria-hidden="true" />
          </span>
          <span className="type-caption text-text-subtle">{t("simulator.phone.business")}</span>
        </div>
      </header>

      <div tabIndex={0} className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto bg-[var(--surface-2)] p-3">
        {messages.map((message) => (
          <div
            key={message.id}
            data-sender={message.sender}
            className={cn(
              "flex max-w-[82%] flex-col gap-1",
              message.sender === "patient" ? "self-end items-end" : "self-start items-start",
            )}
          >
            <div
              className={cn(
                "rounded-[var(--radius-card)] px-3 py-2 type-body text-text",
                message.sender === "patient"
                  ? "bg-[var(--accent-soft)]"
                  : "border border-[var(--border)] bg-[var(--surface)]",
              )}
            >
              {message.voiceTranscript ? (
                <span className="mb-1 flex items-center gap-1 type-caption text-text-muted">
                  <Mic className="size-3" aria-hidden="true" />
                  {t("chat.voice")}
                </span>
              ) : null}
              <p className="whitespace-pre-wrap break-words">
                {message.voiceTranscript
                  ? t("simulator.voiceTranscript", { text: message.voiceTranscript })
                  : message.text}
              </p>
            </div>
            <Volatile className="type-caption text-text-subtle">
              {formatTime(message.createdAt)}
            </Volatile>
          </div>
        ))}
        {sending ? (
          <div
            data-testid="typing-indicator"
            className="flex flex-col gap-1 self-start"
            aria-label={t("simulator.typing")}
          >
            <div className="flex items-center gap-1 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] px-3 py-2.5">
              <span className="typing-dot size-1.5 rounded-full bg-[var(--text-subtle)]" />
              <span className="typing-dot size-1.5 rounded-full bg-[var(--text-subtle)] [animation-delay:120ms]" />
              <span className="typing-dot size-1.5 rounded-full bg-[var(--text-subtle)] [animation-delay:240ms]" />
            </div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>

      {quickReplies.length > 0 ? (
        <div className="flex flex-wrap gap-1 border-t border-[var(--border)] bg-[var(--surface)] px-3 pt-2">
          <span className="w-full type-caption text-text-subtle">{t("simulator.quickReplies")}</span>
          {quickReplies.map((reply) => (
            <button
              key={reply}
              type="button"
              disabled={disabled || sending}
              onClick={() => onQuickReply(reply)}
              className="inline-flex h-7 items-center rounded-[var(--radius-pill)] bg-[var(--accent-soft)] px-2.5 type-caption text-[var(--accent)] hover:opacity-90 disabled:opacity-50"
            >
              {reply}
            </button>
          ))}
        </div>
      ) : null}

      <Composer
        onSend={onSend}
        placeholder={t("simulator.phone.placeholder")}
        disabled={disabled || sending}
        className="rounded-b-[var(--radius-dialog)]"
        leftActions={<AttachmentMenu presets={presets} disabled={disabled || sending} onSelect={onAttach} />}
      />
    </section>
  );
}
