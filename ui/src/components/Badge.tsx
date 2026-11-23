import { Lock } from "lucide-react";
import type { ReactNode } from "react";

import { t } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

export type RiskLevel = "low" | "medium" | "high";
export type ConversationStatus = "bot" | "human" | "pending_approval" | "locked" | "closed";
export type ClassificationLevel = "P0" | "P1" | "P2" | "P3" | "P4";

export type BadgeTone = "neutral" | "accent" | "success" | "warning" | "danger" | "info";

const TONES: Record<BadgeTone, string> = {
  neutral: "bg-[var(--surface-2)] text-[var(--text-muted)]",
  accent: "bg-[var(--accent-soft)] text-[var(--accent)]",
  success: "bg-[var(--success-soft)] text-[var(--success-fg)]",
  warning: "bg-[var(--warning-soft)] text-[var(--warning-fg)]",
  danger: "bg-[var(--danger-soft)] text-[var(--danger-fg)]",
  info: "bg-[var(--info-soft)] text-[var(--info-fg)]",
};

export function Badge({
  tone = "neutral",
  icon,
  children,
  className,
}: {
  tone?: BadgeTone;
  icon?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      data-tone={tone}
      className={cn(
        "inline-flex h-5 items-center gap-1 rounded-[var(--radius-pill)] px-2 type-caption whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {icon}
      {children}
    </span>
  );
}

const RISK_TONE: Record<RiskLevel, BadgeTone> = {
  low: "success",
  medium: "warning",
  high: "danger",
};

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  return <Badge tone={RISK_TONE[risk]}>{t(`badge.risk.${risk}`)}</Badge>;
}

export function StatusBadge({ status }: { status: ConversationStatus }) {
  const tone: BadgeTone =
    status === "bot"
      ? "accent"
      : status === "human"
        ? "info"
        : status === "pending_approval"
          ? "warning"
          : status === "locked"
            ? "danger"
            : "neutral";
  return <Badge tone={tone}>{t(`badge.status.${status}`)}</Badge>;
}

const CLASSIFICATION_TONE: Record<ClassificationLevel, BadgeTone> = {
  P0: "info",
  P1: "warning",
  P2: "warning",
  P3: "danger",
  P4: "danger",
};

export function ClassificationBadge({ level }: { level: ClassificationLevel }) {
  const locked = level === "P3" || level === "P4";
  return (
    <Badge
      tone={CLASSIFICATION_TONE[level]}
      icon={locked ? <Lock className="size-3" aria-hidden="true" /> : undefined}
    >
      {t(`badge.classification.${level}`)}
    </Badge>
  );
}
