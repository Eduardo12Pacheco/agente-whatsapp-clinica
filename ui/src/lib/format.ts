import { DAYS_LONG, MONTHS_SHORT } from "@/i18n/es-EC";

const CLINIC_TZ = "America/Guayaquil";
const NBSP = "\u00a0";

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
  year: number;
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
    year: Number(get("year")),
  };
}

/** "1 dic 2026, 09:00" in clinic-local time (DESIGN §10). */
export function formatDateTime(value: string | Date): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat("es-EC", {
    timeZone: CLINIC_TZ,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

/** "1 dic 2026, 09:00" in clinic-local time; kept as the suite's compact date. */
export function formatDayTime(value: string | Date): string {
  return formatDateTime(value);
}
/** "22 nov, 22:30" for chart axes that need date and time without the year. */
export function formatShortDateTime(value: string | Date): string {
  const parts = clinicParts(value);
  return `${parts.day} ${MONTHS_SHORT[parts.month - 1] ?? ""}, ${pad(parts.hours)}:${pad(
    parts.minutes,
  )}`;
}

/** One fixed unit for a latency axis: "9.804 ms" (T31/WP-8). */
export function formatLatencyAxis(ms: number): string {
  const safe = Number.isFinite(ms) ? Math.max(0, ms) : 0;
  return `${formatNumber(Math.round(safe))} ms`;
}

/** "1 dic 2026" in clinic-local time; date-only values stay on the intended day. */
export function formatDate(value: string | Date): string {
  const date =
    typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)
      ? new Date(`${value}T12:00:00-05:00`)
      : typeof value === "string"
        ? new Date(value)
        : value;
  return new Intl.DateTimeFormat("es-EC", {
    timeZone: CLINIC_TZ,
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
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
  } ${right.year}`;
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

/** Metrics and scores: es-EC decimals, never more than two (DESIGN §10). */
export function formatMetric(value: number): string {
  if (!Number.isFinite(value)) return "0";
  return new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(value);
}

/** A 0–1 rate rendered as "76,2 %" with a non-breaking space (DESIGN §10). */
export function formatPercent(fraction: number): string {
  return formatPercentValue((Number.isFinite(fraction) ? fraction : 0) * 100);
}

/** A 0–100 value rendered as "76,2 %" with a non-breaking space (DESIGN §10). */
export function formatPercentValue(value: number): string {
  const safe = Number.isFinite(value) ? value : 0;
  const formatted = new Intl.NumberFormat("es-EC", {
    style: "percent",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(safe / 100);
  return formatted.replace("%", `${NBSP}%`);
}

/** "IC 95 %: 0,67–0,82" (DESIGN §10). */
export function formatInterval(low: number, high: number, level = 95): string {
  return `IC ${level} %: ${formatMetric(low)}–${formatMetric(high)}`;
}

/** Exactly one unit: "420 ms" or "1,2 s" (DESIGN §9/§10). */
export function formatLatency(ms: number): string {
  const safe = Number.isFinite(ms) ? Math.max(0, ms) : 0;
  if (safe < 1_000) return `${formatNumber(Math.round(safe))} ms`;
  return `${formatMetric(safe / 1_000)} s`;
}

/** First eight characters of an id's canonical display form (DESIGN §10). */
export function shortId(value: string | null | undefined): string {
  const text = value ?? "";
  return text.length > 8 ? text.slice(0, 8) : text;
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
