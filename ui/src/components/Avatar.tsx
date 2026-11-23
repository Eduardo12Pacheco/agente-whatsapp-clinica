import { initials } from "@/lib/format";
import { cn } from "@/lib/cn";

/** Initials avatar (36 px by default) in the accent-soft circle. */
export function Avatar({
  name,
  size = "md",
  className,
}: {
  name: string | null | undefined;
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] font-medium text-[var(--accent)]",
        size === "sm" ? "size-7 type-caption" : "size-9 type-small",
        className,
      )}
    >
      {initials(name)}
    </span>
  );
}
