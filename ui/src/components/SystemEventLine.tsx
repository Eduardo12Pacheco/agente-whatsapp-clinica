import { useState, type ReactNode } from "react";

import { ChevronDown, ChevronRight } from "./icons";
import { Volatile } from "./Volatile";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

/** Centered 12 px system line, expandable to redacted details (DESIGN §4). */
export function SystemEventLine({
  icon,
  label,
  time,
  details,
}: {
  icon?: ReactNode;
  label: string;
  time?: string;
  details?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const expandable = details !== undefined && details !== null;
  return (
    <div className="flex flex-col items-center gap-1 py-1">
      <div className="flex items-center gap-1.5 type-caption text-text-subtle">
        {icon}
        <span>{label}</span>
        {time ? (
          <Volatile as="span" className="type-caption text-text-subtle">
            {time}
          </Volatile>
        ) : null}
        {expandable ? (
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            className="inline-flex items-center gap-0.5 text-[var(--accent)]"
          >
            {open ? (
              <ChevronDown className="size-3" aria-hidden="true" />
            ) : (
              <ChevronRight className="size-3" aria-hidden="true" />
            )}
            {open ? t("chat.hideDetails") : t("chat.details")}
          </button>
        ) : null}
      </div>
      {open && expandable ? (
        <div
          className={cn(
            "w-full max-w-md rounded border border-[var(--border)] bg-[var(--surface)] p-2",
          )}
        >
          {details}
        </div>
      ) : null}
    </div>
  );
}
