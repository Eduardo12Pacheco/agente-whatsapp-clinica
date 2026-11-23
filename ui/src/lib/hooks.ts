import { useEffect, useState } from "react";

export type ListNavigationOptions = {
  count: number;
  onActivate?: (index: number) => void;
  enabled?: boolean;
  initialIndex?: number;
};

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName.toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select") return true;
  return target.isContentEditable;
}

/**
 * Shared `j/k` + arrow + Enter list navigation (T16 addition used by the inbox,
 * approvals and patients screens). It is a no-op while the user types in a field.
 */
export function useListNavigation({
  count,
  onActivate,
  enabled = true,
  initialIndex = -1,
}: ListNavigationOptions): {
  activeIndex: number;
  setActiveIndex: (index: number) => void;
} {
  const [activeIndex, setActiveIndex] = useState(initialIndex);

  useEffect(() => {
    if (!enabled) return undefined;
    const handler = (event: KeyboardEvent) => {
      if (event.defaultPrevented || isTypingTarget(event.target)) return;
      if (count <= 0) return;
      if (event.key === "j" || event.key === "ArrowDown") {
        event.preventDefault();
        setActiveIndex((current) => (current + 1 >= count ? 0 : current + 1));
      } else if (event.key === "k" || event.key === "ArrowUp") {
        event.preventDefault();
        setActiveIndex((current) => (current - 1 < 0 ? count - 1 : current - 1));
      } else if (event.key === "Enter") {
        setActiveIndex((current) => {
          if (current >= 0 && current < count) onActivate?.(current);
          return current;
        });
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [enabled, count, onActivate]);

  const clamped =
    count === 0 ? -1 : activeIndex >= 0 ? Math.min(activeIndex, count - 1) : activeIndex;
  return { activeIndex: clamped, setActiveIndex };
}

/** Register the Ctrl/⌘+K command-palette shortcut. */
export function useCommandPaletteHotkey(onToggle: () => void): void {
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onToggle();
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [onToggle]);
}

/** Debounce a changing value (used by search inputs). */
export function useDebouncedValue<T>(value: T, delayMs = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}
