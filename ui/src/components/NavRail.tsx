import { NavLink } from "react-router";

import {
  Activity,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  Inbox,
  ScrollText,
  Settings,
  ShieldCheck,
  Smartphone,
  Users,
  type LucideIcon,
} from "./icons";
import { Tooltip } from "./Tooltip";

import { t, type I18nKey } from "@/i18n/es-EC";
import { cn } from "@/lib/cn";

type NavItem = { to: string; key: I18nKey; icon: LucideIcon; badge?: number };

const MAIN_ITEMS: NavItem[] = [
  { to: "/bandeja", key: "nav.bandeja", icon: Inbox },
  { to: "/simulador", key: "nav.simulador", icon: Smartphone },
  { to: "/aprobaciones", key: "nav.aprobaciones", icon: ShieldCheck },
  { to: "/pacientes", key: "nav.pacientes", icon: Users },
  { to: "/agenda", key: "nav.agenda", icon: CalendarDays },
];

const FOOTER_ITEMS: NavItem[] = [
  { to: "/auditoria", key: "nav.auditoria", icon: ScrollText },
  { to: "/trazas", key: "nav.trazas", icon: Activity },
  { to: "/evaluacion", key: "nav.evaluacion", icon: FlaskConical },
  { to: "/ajustes", key: "nav.ajustes", icon: Settings },
];

/** 64 px icon rail, collapsed by default, expands to 220 px (DESIGN §9). */
export function NavRail({
  expanded,
  onToggle,
  counts = {},
}: {
  expanded: boolean;
  onToggle: () => void;
  counts?: Partial<Record<"inbox" | "approvals", number>>;
}) {
  const renderItem = (item: NavItem) => {
    const Icon = item.icon;
    const badge =
      item.to === "/bandeja"
        ? counts.inbox
        : item.to === "/aprobaciones"
          ? counts.approvals
          : undefined;
    const link = (
      <NavLink
        key={item.to}
        to={item.to}
        aria-label={t(item.key)}
        className={({ isActive }) =>
          cn(
            "relative flex h-10 items-center gap-3 rounded-[var(--radius-input)] px-3 text-text-muted transition-colors duration-[var(--motion-hover)] hover:bg-[var(--surface-2)]",
            isActive &&
              "bg-[var(--accent-soft)] text-[var(--accent)] before:absolute before:inset-y-1 before:left-0 before:w-[3px] before:rounded-full before:bg-[var(--accent)]",
          )
        }
      >
        <Icon className="size-5 shrink-0" aria-hidden="true" strokeWidth={1.5} />
        {expanded ? <span className="truncate type-small font-medium">{t(item.key)}</span> : null}
        {badge && badge > 0 ? (
          <span
            className={cn(
              "inline-flex items-center justify-center rounded-[var(--radius-pill)] bg-[var(--danger)] type-caption text-[var(--danger-button-fg)]",
              expanded
                ? "ml-auto min-w-5 px-1"
                : "absolute left-[26px] top-0 h-4 min-w-4 px-1",
            )}
          >
            {badge}
          </span>
        ) : null}
      </NavLink>
    );
    return expanded ? (
      <div key={item.to}>{link}</div>
    ) : (
      <Tooltip key={item.to} label={t(item.key)} side="right">
        <div>{link}</div>
      </Tooltip>
    );
  };

  return (
    <nav
      aria-label={t("nav.label")}
      data-expanded={expanded}
      className={cn(
        "flex h-full shrink-0 flex-col gap-1 border-r border-[var(--border)] bg-[var(--surface)] p-2",
        expanded ? "w-[220px]" : "w-16",
      )}
    >
      <div className="flex flex-1 flex-col gap-1">{MAIN_ITEMS.map(renderItem)}</div>
      <div
        data-testid="nav-divider"
        aria-hidden="true"
        className="my-1 border-t border-[var(--border)]"
      />
      <div className="flex flex-col gap-1">{FOOTER_ITEMS.map(renderItem)}</div>
      <Tooltip label={expanded ? t("nav.collapse") : t("nav.expand")} side="right">
        <button
          type="button"
          onClick={onToggle}
          aria-label={expanded ? t("nav.collapse") : t("nav.expand")}
          className="mt-1 flex h-9 items-center justify-center rounded-[var(--radius-input)] text-text-muted hover:bg-[var(--surface-2)]"
        >
          {expanded ? (
            <ChevronLeft className="size-4" aria-hidden="true" strokeWidth={1.5} />
          ) : (
            <ChevronRight className="size-4" aria-hidden="true" strokeWidth={1.5} />
          )}
        </button>
      </Tooltip>
    </nav>
  );
}
