import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/cn";

import { Tooltip } from "./Tooltip";

export type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  children: ReactNode;
  tone?: "default" | "danger";
};

/** 36×36 icon-only button with a mandatory tooltip and accessible label. */
export function IconButton({
  label,
  children,
  tone = "default",
  className,
  ...rest
}: IconButtonProps) {
  return (
    <Tooltip label={label}>
      <button
        {...rest}
        type={rest.type ?? "button"}
        aria-label={label}
        className={cn(
          "inline-flex size-9 items-center justify-center rounded-[var(--radius-input)] border border-transparent bg-transparent transition-colors duration-[var(--motion-hover)] hover:bg-[var(--surface-2)] disabled:cursor-not-allowed disabled:opacity-50",
          tone === "danger" ? "text-[var(--danger)]" : "text-[var(--text-muted)]",
          className,
        )}
      >
        {children}
      </button>
    </Tooltip>
  );
}
