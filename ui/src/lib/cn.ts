import clsx, { type ClassValue } from "clsx";

/** Merge conditional class names. */
export function cn(...values: ClassValue[]): string {
  return clsx(values);
}
