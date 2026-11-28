import { useState } from "react";

import { Copy } from "./icons";
import { Tooltip } from "./Tooltip";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

/** First 8 characters of an identifier, with tooltip and copy action (DESIGN §9). */
export function ShortId({
  value,
  className,
  compact = false,
}: {
  value: string;
  className?: string;
  compact?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const short = value.length > 8 ? value.slice(0, 8) : value;
  const copy = () => {
    void navigator.clipboard?.writeText(value);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1_500);
  };
  return (
    <Tooltip label={copied ? t("common.copied") : t("id.copy")}>
      <button
        type="button"
        onClick={copy}
        title={value}
        aria-label={t("id.copy")}
        className={cn(
          "inline-flex max-w-full items-center gap-1 rounded-[var(--radius-input)] font-mono type-caption text-text-muted hover:text-text",
          className,
        )}
      >
        <span className="truncate">{short}</span>
        {compact ? null : <Copy className="size-3 shrink-0" aria-hidden="true" />}
      </button>
    </Tooltip>
  );
}
