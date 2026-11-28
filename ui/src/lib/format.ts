import { DAYS_LONG, DAYS_SHORT, MONTHS_SHORT } from "@/i18n/es-EC";

const CLINIC_TZ = "America/Guayaquil";

/** Parse an API ISO timestamp, keeping the clinic offset when one is present. */
export function parseClinicDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function clinicParts(value: string | Date): {
  day: number;
  month: number;
  weekday: number;
  hours: number;
  minutes: number;
} {
  const date = typeof value === "string" ? new Date(value) : value;
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: CLINIC_TZ,
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    weekday: "short",
  });
  const parts = formatter.formatToParts(date);
  const get = (type: Intl.DateTimeFormatPartTypes): string =>
    parts.find((part) => part.type === type)?.value ?? "0";
  const weekdayIndex = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(get("weekday"));
  return {
    day: Number(get("day")),
    month: Number(get("month")),
    weekday: weekdayIndex < 0 ? 0 : weekdayIndex,
    hours: Number(get("hour")) % 24,
    minutes: Number(get("minute")),
  };
}

/** "mar 1 dic · 09:00" in clinic-local time. */
export function formatDayTime(value: string | Date): string {
  const parts = clinicParts(value);
  const dayName = DAYS_SHORT[(parts.weekday + 6) % 7] ?? "";
  const month = MONTHS_SHORT[parts.month - 1] ?? "";
  return `${dayName} ${parts.day} ${month} · ${pad(parts.hours)}:${pad(parts.minutes)}`;
}

/** "1 dic 2026" in clinic-local time. */
export function formatDate(value: string | Date): string {
  const parts = clinicParts(value);
  const date = typeof value === "string" ? new Date(value) : value;
  const year = new Intl.DateTimeFormat("en-US", {
    timeZone: CLINIC_TZ,
    year: "numeric",
  }).format(date);
  return `${parts.day} ${MONTHS_SHORT[parts.month - 1] ?? ""} ${year}`;
}

/** "09:00" in clinic-local time. */
export function formatTime(value: string | Date): string {
  const parts = clinicParts(value);
  return `${pad(parts.hours)}:${pad(parts.minutes)}`;
}

/** "lunes 2 de diciembre" in clinic-local time. */
export function formatLongDate(value: string | Date): string {
  const parts = clinicParts(value);
  const dayName = DAYS_LONG[(parts.weekday + 6) % 7] ?? "";
  return `${dayName} ${parts.day} de ${monthLong(parts.month)}`;
}

/** "30 nov – 5 dic 2026" for a week range. */
export function formatWeekRange(start: Date, end: Date): string {
  const left = clinicParts(start);
  const right = clinicParts(end);
  return `${left.day} ${MONTHS_SHORT[left.month - 1] ?? ""} – ${right.day} ${
    MONTHS_SHORT[right.month - 1] ?? ""
  } ${new Intl.DateTimeFormat("en-US", { timeZone: CLINIC_TZ, year: "numeric" }).format(end)}`;
}

/** Human relative time ("hace 2 min"); tolerant of future values. */
export function formatRelative(value: string | Date | null | undefined, now = new Date()): string {
  if (!value) return "";
  const date = typeof value === "string" ? new Date(value) : value;
  const seconds = Math.round((now.getTime() - date.getTime()) / 1000);
  const future = seconds < 0;
  const magnitude = Math.abs(seconds);
  if (magnitude < 45) return "ahora";
  const minutes = Math.round(magnitude / 60);
  if (minutes < 60) return future ? `en ${minutes} min` : `hace ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return future ? `en ${hours} h` : `hace ${hours} h`;
  const days = Math.round(hours / 24);
  return future ? `en ${days} d` : `hace ${days} d`;
}

/** Format a number with Spanish thousands separators. */
export function formatNumber(value: number): string {
  return new Intl.NumberFormat("es-EC").format(value);
}

/** Clamp a number into [min, max]. */
export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

/**
 * Human duration per DESIGN §9: "<1 s", "12 s", "4 min 05 s", "2 h 15 min".
 * Negative or non-finite inputs render as "<1 s" instead of leaking a sign.
 */
export function formatDuration(ms: number): string {
  if (!Number.isFinite(ms)) return "<1 s";
  const total = Math.max(0, Math.round(ms));
  if (total < 1_000) return "<1 s";
  const totalSeconds = Math.floor(total / 1_000);
  if (totalSeconds < 60) return `${totalSeconds} s`;
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  if (minutes < 60) return `${minutes} min ${pad(seconds)} s`;
  const hours = Math.floor(minutes / 60);
  return `${hours} h ${minutes % 60} min`;
}

/** "MM:SS" countdown from milliseconds. */
export function formatCountdown(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
}

/** Initials for an avatar from a display name. */
export function initials(name: string | null | undefined): string {
  const cleaned = (name ?? "").trim();
  if (!cleaned) return "?";
  const parts = cleaned.split(/\s+/).slice(0, 2);
  return parts.map((part) => part.charAt(0).toUpperCase()).join("");
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function monthLong(month: number): string {
  return (
    [
      "enero",
      "febrero",
      "marzo",
      "abril",
      "mayo",
      "junio",
      "julio",
      "agosto",
      "septiembre",
      "octubre",
      "noviembre",
      "diciembre",
    ][month - 1] ?? ""
  );
}
