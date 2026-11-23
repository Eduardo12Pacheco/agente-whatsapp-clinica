import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Link } from "react-router";

import logoMark from "@/assets/logo-mark.svg";
import { Avatar } from "./Avatar";
import { Badge } from "./Badge";
import { LogOut, Search } from "./icons";
import { ThemeToggle } from "./ThemeToggle";
import { Volatile } from "./Volatile";

import { useClock, useReady } from "@/api/queries";
import { t, ROLES } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";
import { formatDayTime, initials } from "@/lib/format";

/** 56 px top bar: brand, command palette, model, demo, theme and user (DESIGN §3). */
export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { user, demo, logout } = useAuth();
  const ready = useReady();
  const clock = useClock();
  const model = ready.data?.model;
  const modelOk = Boolean(model?.ok);
  const provider = model?.provider ?? "";
  const modelName = model?.model ?? "";
  const isDemo = demo || clock.data?.mode === "demo";

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-[var(--border)] bg-[var(--surface)] px-4">
      <Link to="/bandeja" className="flex items-center gap-2">
        <img src={logoMark} alt={t("app.logoAlt")} className="size-7 text-[var(--accent)]" />
        <span className="type-h3 text-text">{t("app.name")}</span>
        <span className="hidden type-small text-text-muted lg:inline">{t("app.product")}</span>
      </Link>

      <div className="flex flex-1 justify-center">
        <button
          type="button"
          onClick={onOpenPalette}
          title={t("topbar.searchLabel")}
          className="flex h-9 w-full max-w-md items-center gap-2 rounded-[var(--radius-input)] border border-[var(--border)] bg-[var(--surface-2)] px-3 type-small text-text-subtle hover:bg-[var(--surface)]"
        >
          <Search className="size-4" aria-hidden="true" />
          <span className="flex-1 text-left">{t("topbar.search")}</span>
        </button>
      </div>

      <div className="flex items-center gap-2">
        <Link to="/ajustes">
          {modelOk ? (
            <Badge tone="success">
              <span className="size-1.5 rounded-full bg-[var(--success)]" aria-hidden="true" />
              {t("topbar.modelLabel", { provider, model: modelName })}
            </Badge>
          ) : (
            <Badge tone="danger">
              <span className="size-1.5 rounded-full bg-[var(--danger)]" aria-hidden="true" />
              {t("topbar.modelUnavailable")}
            </Badge>
          )}
        </Link>
        {isDemo ? (
          <Volatile className="hidden md:inline-flex">
            <Badge tone="info">
              {t("app.demo")}
              {clock.data?.now ? ` · ${formatDayTime(clock.data.now)}` : ""}
            </Badge>
          </Volatile>
        ) : null}
        <ThemeToggle />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              aria-label={
                user
                  ? `${initials(user.username)} ${user.username} ${t(ROLES[user.role])}`
                  : t("topbar.userMenu")
              }
              className="flex items-center gap-2 rounded-[var(--radius-input)] px-1.5 py-1 hover:bg-[var(--surface-2)]"
            >
              <Avatar name={user?.username} size="sm" />{" "}
              <span className="hidden text-left lg:block">
                <span className="block type-small font-medium text-text">{user?.username}</span>{" "}
                <span className="block type-caption text-text-subtle">
                  {user ? t(ROLES[user.role]) : t("app.unknownUser")}
                </span>
              </span>
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content
              align="end"
              sideOffset={6}
              className="z-50 min-w-44 rounded-[var(--radius-card)] border border-[var(--border)] bg-[var(--surface)] p-1 shadow-[var(--shadow-2)]"
            >
              <DropdownMenu.Item
                onSelect={() => void logout()}
                className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 type-small text-text outline-none data-[highlighted]:bg-[var(--surface-2)]"
              >
                <LogOut className="size-4" aria-hidden="true" />
                {t("topbar.logout")}
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </header>
  );
}
