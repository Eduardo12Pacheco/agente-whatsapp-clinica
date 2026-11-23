/**
 * Pure agenda geometry helpers (T18/S63). All business times are rendered in
 * clinic-local time (America/Guayaquil), independent of the browser time zone.
 */

export const CLINIC_TZ = "America/Guayaquil";
export const OPENING_HOUR = 8;
export const CLOSING_HOUR = 19;
export const SATURDAY_CLOSING_HOUR = 13;
export const PIXELS_PER_MINUTE = 1.2;
export const HOUR_HEIGHT = 60 * PIXELS_PER_MINUTE;
export const DAY_COLUMNS = 6;

export type TimeBlock = { id: string; startAt: string; endAt: string };
export type BlockLane = { lane: number; lanes: number };

function parts(value: string): {
  year: string;
  month: string;
  day: string;
  hour: number;
  minute: number;
} {
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: CLINIC_TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const entries = formatter.formatToParts(new Date(value));
  const get = (type: Intl.DateTimeFormatPartTypes): string =>
    entries.find((entry) => entry.type === type)?.value ?? "0";
  return {
    year: get("year"),
    month: get("month"),
    day: get("day"),
    hour: Number(get("hour")) % 24,
    minute: Number(get("minute")),
  };
}

/** "2026-12-02" in clinic-local time. */
export function clinicDateKey(value: string): string {
  const valueParts = parts(value);
  return `${valueParts.year}-${valueParts.month}-${valueParts.day}`;
}

/** Parse a plain `YYYY-MM-DD` key as a UTC noon instant (no timezone drift). */
function dateKeyToUtc(key: string): Date {
  return new Date(`${key}T12:00:00Z`);
}

/** Monday ISO date for the week containing `value`. */
export function mondayOf(value: string): string {
  const date = dateKeyToUtc(clinicDateKey(value));
  const offset = (date.getUTCDay() + 6) % 7;
  date.setUTCDate(date.getUTCDate() - offset);
  return date.toISOString().slice(0, 10);
}

export function addDays(key: string, days: number): string {
  const date = dateKeyToUtc(key);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** The six visible day keys (Monday–Saturday) of a week. */
export function weekDates(mondayKey: string): string[] {
  return Array.from({ length: DAY_COLUMNS }, (_, index) => addDays(mondayKey, index));
}

/** 0 = Monday … 6 = Sunday. */
export function weekdayIndex(key: string): number {
  return (dateKeyToUtc(key).getUTCDay() + 6) % 7;
}

/** Minutes from 08:00 for a clinic timestamp (negative before opening). */
export function minutesSinceOpening(value: string): number {
  const valueParts = parts(value);
  return valueParts.hour * 60 + valueParts.minute - OPENING_HOUR * 60;
}

/** Absolute geometry of an appointment inside one day column. */
export function blockGeometry(startAt: string, endAt: string): { top: number; height: number } {
  const top = minutesSinceOpening(startAt) * PIXELS_PER_MINUTE;
  const end = minutesSinceOpening(endAt);
  const height = Math.max((end - minutesSinceOpening(startAt)) * PIXELS_PER_MINUTE, 18);
  return { top, height };
}

/** Closing hour for a clinic weekday (0 = Monday). */
export function closingHour(weekday: number): number {
  if (weekday === 6) return 0;
  if (weekday === 5) return SATURDAY_CLOSING_HOUR;
  return CLOSING_HOUR;
}

function overlaps(a: TimeBlock, b: TimeBlock): boolean {
  return (
    new Date(a.startAt).getTime() < new Date(b.endAt).getTime() &&
    new Date(b.startAt).getTime() < new Date(a.endAt).getTime()
  );
}

/**
 * Side-by-side lanes for overlapping blocks. Valid data never overlaps for one
 * practitioner; the fallback keeps the UI legible if it ever happens (S63).
 */
export function laneLayout(blocks: TimeBlock[]): Record<string, BlockLane> {
  const result: Record<string, BlockLane> = {};
  for (const block of blocks) {
    const overlapping = blocks.filter((other) => overlaps(block, other));
    const sorted = [...overlapping].sort(
      (a, b) => new Date(a.startAt).getTime() - new Date(b.startAt).getTime(),
    );
    const lanes: TimeBlock[][] = [];
    for (const item of sorted) {
      const lane = lanes.findIndex((laneItems) =>
        laneItems.every((other) => !overlaps(other, item)),
      );
      if (lane === -1) lanes.push([item]);
      else lanes[lane]?.push(item);
    }
    const lane = lanes.findIndex((laneItems) => laneItems.some((item) => item.id === block.id));
    result[block.id] = { lane: Math.max(lane, 0), lanes: Math.max(lanes.length, 1) };
  }
  return result;
}
