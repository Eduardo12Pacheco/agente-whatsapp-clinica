import { useCallback, useRef, useState } from "react";

import { Paperclip, Send } from "./icons";
import { IconButton } from "./IconButton";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

/** Auto-growing composer; Enter sends, Shift+Enter inserts a newline. */
export function Composer({
  onSend,
  placeholder,
  disabled = false,
  leftActions,
  className,
}: {
  onSend: (text: string) => void;
  placeholder?: string;
  disabled?: boolean;
  leftActions?: React.ReactNode;
  className?: string;
}) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const resize = useCallback(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 132)}px`;
  }, []);

  const submit = () => {
    const text = value.trim();
    if (!text || disabled) return;
    onSend(text);
    setValue("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  return (
    <div
      className={cn(
        "flex items-end gap-2 border-t border-[var(--border)] bg-[var(--surface)] p-3",
        className,
      )}
    >
      <div className="flex items-center gap-1">
        {leftActions ?? (
          <IconButton label={t("composer.attach")} disabled={disabled}>
            <Paperclip className="size-4" aria-hidden="true" />
          </IconButton>
        )}
      </div>
      <textarea
        ref={textareaRef}
        value={value}
        rows={1}
        disabled={disabled}
        placeholder={placeholder ?? t("composer.placeholder")}
        aria-label={placeholder ?? t("composer.placeholder")}
        onChange={(event) => {
          setValue(event.target.value);
          resize();
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        className="max-h-[132px] min-h-9 flex-1 resize-none rounded-[var(--radius-input)] border border-[var(--border)] bg-[var(--surface)] px-3 py-2 type-body text-text placeholder:text-text-subtle focus-visible:shadow-[var(--focus-ring)] disabled:opacity-60"
      />
      <IconButton
        label={t("composer.send")}
        disabled={disabled || value.trim().length === 0}
        onClick={submit}
        className="bg-[var(--accent)] text-[var(--accent-fg)] hover:opacity-90"
      >
        <Send className="size-4" aria-hidden="true" />
      </IconButton>
    </div>
  );
}
