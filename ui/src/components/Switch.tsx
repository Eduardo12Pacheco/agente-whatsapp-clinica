import * as SwitchPrimitive from "@radix-ui/react-switch";
import { useId } from "react";

import { cn } from "@/lib/cn";

export type SwitchProps = {
  label: string;
  checked?: boolean;
  defaultChecked?: boolean;
  onCheckedChange?: (checked: boolean) => void;
  disabled?: boolean;
  hint?: string;
  className?: string;
};

/** Radix switch with an adjacent label (DESIGN §4). */
export function Switch({
  label,
  checked,
  defaultChecked,
  onCheckedChange,
  disabled,
  hint,
  className,
}: SwitchProps) {
  const id = useId();
  return (
    <div className={cn("flex items-start gap-3", className)}>
      <SwitchPrimitive.Root
        id={id}
        checked={checked}
        defaultChecked={defaultChecked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        className="relative mt-0.5 h-5 w-9 shrink-0 rounded-[var(--radius-pill)] border border-transparent bg-[var(--surface-2)] transition-colors data-[state=checked]:bg-[var(--accent)] focus-visible:shadow-[var(--focus-ring)] disabled:opacity-50"
      >
        <SwitchPrimitive.Thumb className="block size-4 translate-x-0.5 rounded-full bg-[var(--surface)] shadow-[var(--shadow-1)] transition-transform data-[state=checked]:translate-x-[18px] dark:bg-[var(--accent-fg)]" />
      </SwitchPrimitive.Root>
      <div className="flex flex-col gap-0.5">
        <label htmlFor={id} className="type-small text-text">
          {label}
        </label>
        {hint ? <p className="type-caption text-text-subtle">{hint}</p> : null}
      </div>
    </div>
  );
}
