import { useId, type TextareaHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type TextareaProps = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  label: string;
  hint?: string;
  error?: string;
};

/** Textarea with a label above and helper/error text below (DESIGN §4). */
export function Textarea({ label, hint, error, className, id, ...rest }: TextareaProps) {
  const generated = useId();
  const fieldId = id ?? generated;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={fieldId} className="type-small font-medium text-text-muted">
        {label}
      </label>
      <textarea
        {...rest}
        id={fieldId}
        aria-invalid={error ? true : undefined}
        className={cn(
          "min-h-20 w-full rounded-[var(--radius-input)] border bg-[var(--surface)] px-3 py-2 type-body text-text placeholder:text-text-subtle focus-visible:shadow-[var(--focus-ring)] disabled:cursor-not-allowed disabled:opacity-60",
          error ? "border-[var(--danger)]" : "border-[var(--border)]",
          className,
        )}
      />
      {error ? (
        <p className="type-caption text-[var(--danger)]">{error}</p>
      ) : hint ? (
        <p className="type-caption text-text-subtle">{hint}</p>
      ) : null}
    </div>
  );
}
