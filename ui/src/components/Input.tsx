import { useId, type InputHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type InputProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  hint?: string;
  error?: string;
};

/** Input with a label above and helper/error text below (DESIGN §4). */
export function Input({ label, hint, error, className, id, ...rest }: InputProps) {
  const generated = useId();
  const inputId = id ?? generated;
  const describedBy = error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={inputId} className="type-small font-medium text-text-muted">
        {label}
      </label>
      <input
        {...rest}
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(
          "h-9 w-full rounded-[var(--radius-input)] border bg-[var(--surface)] px-3 type-body text-text placeholder:text-text-subtle focus-visible:shadow-[var(--focus-ring)] disabled:cursor-not-allowed disabled:opacity-60",
          error ? "border-[var(--danger)]" : "border-[var(--border)]",
          className,
        )}
      />
      {error ? (
        <p id={`${inputId}-error`} className="type-caption text-[var(--danger)]">
          {error}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className="type-caption text-text-subtle">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
