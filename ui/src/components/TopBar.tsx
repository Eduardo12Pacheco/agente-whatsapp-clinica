import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Link } from "react-router";

import { Avatar } from "./Avatar";
import { Logo } from "./Logo";
import { ChevronDown, LogOut, Search } from "./icons";
import { ThemeToggle } from "./ThemeToggle";
import { Volatile } from "./Volatile";

import { useClock, useReady, type ReadyResponse } from "@/api/queries";
import { t } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { formatDayTime } from "@/lib/format";

type ModelStatus = ReadyResponse["model"];

/** Human model pill per DESIGN §9/§10: never raw provider ids. */
export function modelPillLabel(model: ModelStatus | undefined): string {
  if (!model?.ok) return t("topbar.modelUnavailable");
  const name = model.model ?? "";
  switch (model.provider) {
    case "fake":
      return t("topbar.modelDemo");
    case "ollama":
      return t("topbar.modelOllama", { model: name });
    case "openai":
      return t("topbar.modelOpenai", { model: name });
    default:
      return name || t("topbar.modelUnavailable");
  }
}

function isMacPlatform(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Mac|iPhone|iPad/.test(navigator.platform ?? "");
}

/** 56 px top bar spanning the full window width, above the rail (DESIGN §10). */
export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { user, demo, logout } = useAuth();
  const ready = useReady();
  const clock = useClock();
  const model = ready.data?.model;
  const modelOk = Boolean(model?.ok);
  const isDemo = demo || clock.data?.mode === "demo";

  return (
    <header className="relative flex h-14 w-full shrink-0 items-center border-b border-[var(--border)] bg-[var(--surface)] pl-4 pr-4">
      <Link to="/bandeja" className="flex shrink-0 items-center">
        <Logo />
        <span className="ml-[10px] type-h3 text-text">{t("app.name")}</span>
        <span className="ml-2 type-body text-text-muted">{t("app.product")}</span>
      </Link>

      <div className="pointer-events-none absolute inset-x-0 top-1/2 flex -translate-y-1/2 justify-center px-4">
        <button
          type="button"
          data-testid="command-trigger"
          onClick={onOpenPalette}
          title={t("topbar.searchLabel")}
          className="pointer-events-auto flex h-9 w-[min(420px,36vw)] items-center gap-2 rounded-[var(--radius-input)] border border-[var(--border)] bg-[var(--surface-2)] px-3 type-small text-text-subtle hover:bg-[var(--surface)]"
        >
          <Search className="size-4 shrink-0" aria-hidden="true" />
          <span className="flex-1 truncate text-left">{t("topbar.search")}</span>
          <kbd className="shrink-0 rounded border border-[var(--border)] bg-[var(--surface)] px-1.5 font-mono type-caption text-text-subtle">
            {isMacPlatform() ? t("topbar.kbd.mac") : t("topbar.kbd.ctrl")}
          </kbd>
        </button>
      </div>

      <div data-testid="topbar-right" className="ml-auto flex shrink-0 items-center gap-2">
        <Link
          data-testid="model-pill"
          to="/ajustes"
          title={modelOk ? undefined : t("topbar.modelUnavailableHint")}
          className={cn(
            "inline-flex h-6 items-center gap-2 rounded-[999px] px-2 type-caption whitespace-nowrap",
            modelOk
              ? "bg-[var(--success-soft)] text-[var(--success-fg)]"
              : "bg-[var(--danger-soft)] text-[var(--danger-fg)]",
          )}
        >
          <span
            data-testid="model-dot"
            aria-hidden="true"
            className={cn(
              "block size-2 rounded-[999px]",
              modelOk ? "bg-[var(--success)]" : "bg-[var(--danger)]",
            )}
          />
          {modelPillLabel(model)}
        </Link>
        {isDemo ? (
          <span data-testid="demo-pill" className="inline-flex">
            <Volatile
              title={
                clock.data?.now
                  ? t("topbar.demoClock", { time: formatDayTime(clock.data.now) })
                  : t("app.demo")
              }
            >
              <span className="inline-flex h-5 items-center rounded-[999px] bg-[var(--accent-soft)] px-2 type-caption whitespace-nowrap text-[var(--accent)]">
                {t("app.demo")}
              </span>
            </Volatile>
          </span>
        ) : null}
        <ThemeToggle />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button
              type="button"
              data-testid="user-menu"
              className="flex items-center gap-2 rounded-[var(--radius-input)] px-1 py-1 hover:bg-[var(--surface-2)]"
            >
              <Avatar name={user?.username} size="sm" />
              <span
                className="max-w-[140px] truncate type-body text-text"
                title={user?.username ?? undefined}
              >
                {user?.username ?? t("app.unknownUser")}
              </span>
              <ChevronDown className="size-4 shrink-0 text-text-subtle" aria-hidden="true" />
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
