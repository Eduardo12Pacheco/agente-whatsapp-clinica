import { cn } from "@/lib/cn";

/**
 * Human catalogue label with the machine code as secondary mono text
 * (DESIGN §10: raw identifiers never appear alone).
 */
export function CatalogLabel({
  name,
  code,
  className,
}: {
  name?: string | null;
  code?: string | null;
  className?: string;
}) {
  const label = name || code;
  if (!label) return <span className="text-text-subtle">—</span>;
  return (
    <span
      className={cn("inline-flex min-w-0 items-baseline gap-1.5", className)}
      title={code ? `${label} (${code})` : label}
    >
      <span className="truncate">{label}</span>
      {name && code ? (
        <span className="shrink-0 font-mono type-caption text-text-subtle">{code}</span>
      ) : null}
    </span>
  );
}
