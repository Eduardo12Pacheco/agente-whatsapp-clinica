import { Command } from "cmdk";
import { useNavigate } from "react-router";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { LogOut, Moon, Search } from "./icons";

import { t } from "@/i18n/es-EC";
import { useAuth } from "@/lib/auth";
import { useTheme } from "@/lib/theme";

const DESTINATIONS = [
  { path: "/bandeja", key: "nav.bandeja" },
  { path: "/simulador", key: "nav.simulador" },
  { path: "/aprobaciones", key: "nav.aprobaciones" },
  { path: "/pacientes", key: "nav.pacientes" },
  { path: "/agenda", key: "nav.agenda" },
  { path: "/auditoria", key: "nav.auditoria" },
  { path: "/trazas", key: "nav.trazas" },
  { path: "/evaluacion", key: "nav.evaluacion" },
  { path: "/ajustes", key: "nav.ajustes" },
] as const;

/** ⌘K/Ctrl+K command palette built with cmdk inside a Radix dialog. */
export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const navigate = useNavigate();
  const { toggleTheme } = useTheme();
  const { logout } = useAuth();

  const run = (action: () => void) => {
    onOpenChange(false);
    action();
  };

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <DialogPrimitive.Content className="fixed left-1/2 top-[15%] z-50 w-[560px] max-w-[calc(100vw-2rem)] -translate-x-1/2 rounded-[var(--radius-dialog)] border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-2)]">
          <DialogPrimitive.Title className="sr-only">{t("command.title")}</DialogPrimitive.Title>
          <Command label={t("command.title")}>
            <div className="flex items-center gap-2 border-b border-[var(--border)] px-3">
              <Search className="size-4 text-text-subtle" aria-hidden="true" />
              <Command.Input
                autoFocus
                placeholder={t("command.placeholder")}
                className="h-11 flex-1 bg-transparent type-body text-text outline-none placeholder:text-text-subtle"
              />
            </div>
            <Command.List className="max-h-80 overflow-y-auto p-2">
              <Command.Empty className="px-2 py-6 text-center type-small text-text-muted">
                {t("command.empty")}
              </Command.Empty>
              <Command.Group
                heading={t("command.navigation")}
                className="type-caption text-text-subtle"
              >
                {DESTINATIONS.map((destination) => (
                  <Command.Item
                    key={destination.path}
                    value={t(destination.key)}
                    onSelect={() => run(() => navigate(destination.path))}
                    className="flex cursor-pointer items-center gap-2 rounded px-2 py-2 type-small text-text data-[selected=true]:bg-[var(--surface-2)]"
                  >
                    {t(destination.key)}
                  </Command.Item>
                ))}
              </Command.Group>
              <Command.Group
                heading={t("command.actions")}
                className="type-caption text-text-subtle"
              >
                <Command.Item
                  value={t("command.toggleTheme")}
                  onSelect={() => run(toggleTheme)}
                  className="flex cursor-pointer items-center gap-2 rounded px-2 py-2 type-small text-text data-[selected=true]:bg-[var(--surface-2)]"
                >
                  <Moon className="size-4" aria-hidden="true" />
                  {t("command.toggleTheme")}
                </Command.Item>
                <Command.Item
                  value={t("command.logout")}
                  onSelect={() => run(() => void logout())}
                  className="flex cursor-pointer items-center gap-2 rounded px-2 py-2 type-small text-text data-[selected=true]:bg-[var(--surface-2)]"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                  {t("command.logout")}
                </Command.Item>
              </Command.Group>
            </Command.List>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
