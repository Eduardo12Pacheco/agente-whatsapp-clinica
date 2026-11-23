import type { HTMLAttributes, ReactNode, ThHTMLAttributes, TdHTMLAttributes } from "react";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

/** Table frame with vertical scrolling and horizontal overflow guard. */
export function Table({
  children,
  className,
  "aria-label": ariaLabel,
}: {
  children: ReactNode;
  className?: string;
  "aria-label"?: string;
}) {
  return (
    <div
      className={cn(
        "w-full overflow-x-auto rounded-[var(--radius-card)] border border-border",
        className,
      )}
    >
      <table aria-label={ariaLabel} className="w-full border-collapse text-left">
        {children}
      </table>
    </div>
  );
}

export function THead({ children }: { children: ReactNode }) {
  return <thead className="sticky top-0 z-10 bg-[var(--surface)]">{children}</thead>;
}

export function TBody({ children }: { children: ReactNode }) {
  return <tbody>{children}</tbody>;
}

export function TR({
  children,
  onClick,
  className,
  ...rest
}: HTMLAttributes<HTMLTableRowElement> & { children: ReactNode }) {
  return (
    <tr
      {...rest}
      onClick={onClick}
      className={cn(
        "h-11 border-t border-[var(--border)] transition-colors duration-[var(--motion-hover)]",
        onClick ? "cursor-pointer hover:bg-[var(--surface-2)]" : "hover:bg-[var(--surface-2)]",
        className,
      )}
    >
      {children}
    </tr>
  );
}

export function TH({
  children,
  numeric,
  className,
  ...rest
}: ThHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }) {
  return (
    <th
      {...rest}
      scope="col"
      className={cn(
        "type-label px-4 py-2 text-text-subtle",
        numeric ? "text-right" : "text-left",
        className,
      )}
    >
      {children}
    </th>
  );
}

export function TD({
  children,
  numeric,
  className,
  ...rest
}: TdHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }) {
  return (
    <td
      {...rest}
      className={cn(
        "px-4 type-body text-text",
        numeric ? "tabular text-right" : "text-left",
        className,
      )}
    >
      {children}
    </td>
  );
}

/** Empty state rendered inside the table frame (DESIGN §4). */
export function TableEmpty({ colSpan, message }: { colSpan: number; message?: string }) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-10 text-center type-small text-text-muted">
        {message ?? t("table.empty")}
      </td>
    </tr>
  );
}
