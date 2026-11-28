import { NavLink } from "react-router";

import {
  Activity,
  CalendarDays,
  ChevronsLeft,
  ChevronsRight,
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

type NavItem = { to: string; key: I18nKey; icon: LucideIcon; testId: string; badge?: number };

const MAIN_ITEMS: NavItem[] = [
  { to: "/bandeja", key: "nav.bandeja", icon: Inbox, testId: "nav-item-bandeja" },
  { to: "/simulador", key: "nav.simulador", icon: Smartphone, testId: "nav-item-simulador" },
  {
    to: "/aprobaciones",
    key: "nav.aprobaciones",
    icon: ShieldCheck,
    testId: "nav-item-aprobaciones",
  },
  { to: "/pacientes", key: "nav.pacientes", icon: Users, testId: "nav-item-pacientes" },
  { to: "/agenda", key: "nav.agenda", icon: CalendarDays, testId: "nav-item-agenda" },
];

const FOOTER_ITEMS: NavItem[] = [
  { to: "/auditoria", key: "nav.auditoria", icon: ScrollText, testId: "nav-item-auditoria" },
  { to: "/trazas", key: "nav.trazas", icon: Activity, testId: "nav-item-trazas" },
  { to: "/evaluacion", key: "nav.evaluacion", icon: FlaskConical, testId: "nav-item-evaluacion" },
  { to: "/ajustes", key: "nav.ajustes", icon: Settings, testId: "nav-item-ajustes" },
];

/** 64 px icon rail, collapsed by default, expands to 220 px (DESIGN §10). */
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
    return (
      <NavLink
        key={item.to}
        to={item.to}
        data-testid={item.testId}
        aria-label={expanded ? undefined : t(item.key)}
        className={cn(
          "group relative flex h-11 w-full items-center text-text-muted",
          expanded ? "gap-3" : "justify-center",
        )}
      >
        {({ isActive }) => (
          <>
            {isActive ? (
              <span
                data-testid="nav-active-bar"
                aria-hidden="true"
                className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-full bg-[var(--accent)]"
              />
            ) : null}
            <span
              className={cn(
                "relative flex size-10 shrink-0 items-center justify-center rounded-[8px] transition-colors duration-[var(--motion-hover)]",
                isActive
                  ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "text-text-muted group-hover:bg-[var(--surface-2)] group-hover:text-text",
                expanded && "ml-3",
              )}
            >
              <Icon className="size-5" aria-hidden="true" strokeWidth={1.5} />
              {badge && badge > 0 ? (
                <span className="absolute -right-1 -top-1 inline-flex h-4 min-w-4 items-center justify-center rounded-[var(--radius-pill)] bg-[var(--danger)] px-1 type-caption text-[var(--danger-button-fg)]">
                  {badge}
                </span>
              ) : null}
            </span>
            {expanded ? (
              <span className="truncate type-small font-medium" title={t(item.key)}>
                {t(item.key)}
              </span>
            ) : null}
          </>
        )}
      </NavLink>
    );
  };

  return (
    <nav
      aria-label={t("nav.label")}
      data-expanded={expanded}
      className={cn(
        "flex h-full shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] py-2",
        expanded ? "w-[220px]" : "w-16",
      )}
    >
      <div className="flex flex-1 flex-col">{MAIN_ITEMS.map(renderItem)}</div>
      <div
        data-testid="nav-divider"
        aria-hidden="true"
        className="mx-3 my-2 border-t border-[var(--border)]"
      />
      <div className="flex flex-col">{FOOTER_ITEMS.map(renderItem)}</div>
      <div className="mt-1 flex justify-center">
        <Tooltip label={expanded ? t("nav.collapse") : t("nav.expand")} side="right">
          <button
            type="button"
            data-testid="nav-toggle"
            onClick={onToggle}
            aria-label={expanded ? t("nav.collapse") : t("nav.expand")}
            className="flex size-9 items-center justify-center rounded-[8px] text-text-muted hover:bg-[var(--surface-2)]"
          >
            {expanded ? (
              <ChevronsLeft className="size-[18px]" aria-hidden="true" strokeWidth={1.5} />
            ) : (
              <ChevronsRight className="size-[18px]" aria-hidden="true" strokeWidth={1.5} />
            )}
          </button>
        </Tooltip>
      </div>
    </nav>
  );
}
