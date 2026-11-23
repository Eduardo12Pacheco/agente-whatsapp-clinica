import * as TabsPrimitive from "@radix-ui/react-tabs";

import { cn } from "@/lib/cn";

export type TabItem = { value: string; label: string; content: React.ReactNode };

/** Radix tabs with the console tab styling. */
export function Tabs({
  items,
  defaultValue,
  value,
  onValueChange,
  className,
}: {
  items: TabItem[];
  defaultValue?: string;
  value?: string;
  onValueChange?: (value: string) => void;
  className?: string;
}) {
  return (
    <TabsPrimitive.Root
      defaultValue={defaultValue ?? items[0]?.value}
      value={value}
      onValueChange={onValueChange}
      className={cn("flex min-h-0 flex-col", className)}
    >
      <TabsPrimitive.List className="flex shrink-0 gap-1 border-b border-[var(--border)] px-2">
        {items.map((item) => (
          <TabsPrimitive.Trigger
            key={item.value}
            value={item.value}
            className="relative h-10 px-3 type-small font-medium text-text-muted data-[state=active]:text-[var(--accent)] data-[state=active]:after:absolute data-[state=active]:after:inset-x-2 data-[state=active]:after:bottom-0 data-[state=active]:after:h-0.5 data-[state=active]:after:bg-[var(--accent)]"
          >
            {item.label}
          </TabsPrimitive.Trigger>
        ))}
      </TabsPrimitive.List>
      {items.map((item) => (
        <TabsPrimitive.Content
          key={item.value}
          value={item.value}
          className="min-h-0 flex-1 overflow-y-auto p-4 focus:outline-none" tabIndex={0}
        >
          {item.content}
        </TabsPrimitive.Content>
      ))}
    </TabsPrimitive.Root>
  );
}
