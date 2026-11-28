import * as SelectPrimitive from "@radix-ui/react-select";
import { useId } from "react";

import { Check, ChevronDown } from "./icons";

import { cn } from "@/lib/cn";

export type SelectOption = { value: string; label: string; disabled?: boolean };

export type SelectProps = {
  label: string;
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  hint?: string;
  error?: string;
  className?: string;
  name?: string;
};

/** Radix select styled to the 36 px field of DESIGN §4. */
export function Select({
  label,
  value,
  defaultValue,
  onValueChange,
  options,
  placeholder,
  disabled,
  hint,
  error,
  className,
  name,
}: SelectProps) {
  const id = useId();
  const selected = options.find((option) => option.value === value);
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label htmlFor={id} className="type-small font-medium whitespace-nowrap text-text-muted">
        {label}
      </label>
      <SelectPrimitive.Root
        value={value}
        defaultValue={defaultValue}
        onValueChange={onValueChange}
        disabled={disabled}
        name={name}
      >
        <SelectPrimitive.Trigger
          id={id}
          aria-label={label}
          aria-invalid={error ? true : undefined}
          title={selected?.label}
          className={cn(
            "flex h-9 w-full items-center justify-between gap-2 overflow-hidden rounded-[var(--radius-input)] border bg-[var(--surface)] px-3 type-body whitespace-nowrap text-text focus-visible:shadow-[var(--focus-ring)] disabled:cursor-not-allowed disabled:opacity-60",
            error ? "border-[var(--danger)]" : "border-[var(--border)]",
          )}
        >
          <SelectPrimitive.Value placeholder={placeholder} className="truncate" />
          <SelectPrimitive.Icon>
            <ChevronDown className="size-4 text-text-muted" aria-hidden="true" />
          </SelectPrimitive.Icon>
        </SelectPrimitive.Trigger>
        <SelectPrimitive.Portal>
          <SelectPrimitive.Content
            position="popper"
            sideOffset={4}
            className="z-50 max-h-72 min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-[var(--radius-input)] border border-border bg-surface shadow-[var(--shadow-2)]"
          >
            <SelectPrimitive.Viewport className="p-1">
              {options.map((option) => (
                <SelectPrimitive.Item
                  key={option.value}
                  value={option.value}
                  disabled={option.disabled}
                  className="relative flex h-8 cursor-default select-none items-center rounded px-8 type-small text-text outline-none data-[highlighted]:bg-[var(--surface-2)] data-[disabled]:opacity-50"
                >
                  <SelectPrimitive.ItemIndicator className="absolute left-2 inline-flex">
                    <Check className="size-4 text-[var(--accent)]" aria-hidden="true" />
                  </SelectPrimitive.ItemIndicator>
                  <SelectPrimitive.ItemText>{option.label}</SelectPrimitive.ItemText>
                </SelectPrimitive.Item>
              ))}
            </SelectPrimitive.Viewport>
          </SelectPrimitive.Content>
        </SelectPrimitive.Portal>
      </SelectPrimitive.Root>
      {error ? (
        <p className="type-caption text-[var(--danger)]">{error}</p>
      ) : hint ? (
        <p className="type-caption text-text-subtle">{hint}</p>
      ) : null}
    </div>
  );
}
