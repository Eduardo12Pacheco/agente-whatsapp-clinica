import { cn } from "@/lib/cn";

/**
 * Wrapper for values that change on their own (times, countdowns, relative
 * times, generated ids). Visual-regression masks every `[data-volatile]` node.
 */
export function Volatile({
  children,
  className,
  title,
  as: Tag = "span",
}: {
  children: React.ReactNode;
  className?: string;
  title?: string;
  as?: "span" | "div" | "time";
}) {
  return (
    <Tag data-volatile="true" title={title} className={cn(className)}>
      {children}
    </Tag>
  );
}
