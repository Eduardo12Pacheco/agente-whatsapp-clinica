import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

const VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--accent)] text-[var(--accent-fg)] border border-transparent hover:opacity-90 active:opacity-80",
  secondary:
    "bg-[var(--surface)] text-[var(--text)] border border-[var(--border)] hover:bg-[var(--surface-2)]",
  ghost: "bg-transparent text-[var(--text)] border border-transparent hover:bg-[var(--surface-2)]",
  danger:
    "bg-[var(--danger)] text-[var(--danger-button-fg)] border border-transparent hover:opacity-90 active:opacity-80",
};

const SIZES: Record<ButtonSize, string> = {
  sm: "h-7 px-3 type-small",
  md: "h-9 px-4 type-body",
  lg: "h-11 px-5 type-body",
};

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  icon?: ReactNode;
  fullWidth?: boolean;
};

/**
 * Button per DESIGN §4. `data-variant` is rendered for the layout-rule e2e
 * checks, and the loading state keeps the label's width reserved.
 */
export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  fullWidth = false,
  className,
  children,
  disabled,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      type={type}
      data-variant={variant}
      data-size={size}
      aria-busy={loading || undefined}
      disabled={disabled || loading}
      className={cn(
        "relative inline-flex select-none items-center justify-center gap-2 rounded-[var(--radius-input)] font-medium transition-colors duration-[var(--motion-hover)] disabled:cursor-not-allowed disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        fullWidth && "w-full",
        className,
      )}
    >
      <span className={cn("inline-flex items-center gap-2", loading && "invisible")}>
        {icon}
        {children}
      </span>
      {loading ? (
        <span
          aria-hidden="true"
          className="absolute inset-0 flex items-center justify-center"
          data-testid="button-spinner"
        >
          <span className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
        </span>
      ) : null}
    </button>
  );
}
