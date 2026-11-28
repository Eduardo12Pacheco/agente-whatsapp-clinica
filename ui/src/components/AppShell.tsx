import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Outlet } from "react-router";

import { connectEventStream } from "@/api/sse";
import { AppShellFrame } from "./AppShellFrame";
import { CommandPalette } from "./CommandPalette";
import { OfflineModelBanner } from "./OfflineModelBanner";

import { useReady } from "@/api/queries";
import { useCommandPaletteHotkey } from "@/lib/hooks";

const NAV_STORAGE_KEY = "clinic-nav-expanded";

function readExpanded(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(NAV_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

function persistExpanded(expanded: boolean): void {
  try {
    window.localStorage.setItem(NAV_STORAGE_KEY, String(expanded));
  } catch {
    // Private mode or a full quota: collapsing still works for this session.
  }
}

/** Authenticated shell: nav rail, top bar, palette, SSE and the routed screen. */
export function AppShell() {
  const queryClient = useQueryClient();
  const [paletteOpen, setPaletteOpen] = useState(false);
  // DESIGN §9: collapsed by default at every width; the toggle persists.
  const [expanded, setExpanded] = useState(readExpanded);
  const ready = useReady();
  const toggleNav = () => {
    setExpanded((value) => {
      const next = !value;
      persistExpanded(next);
      return next;
    });
  };

  useEffect(() => {
    const disconnect = connectEventStream(queryClient);
    return disconnect;
  }, [queryClient]);

  useCommandPaletteHotkey(() => setPaletteOpen((open) => !open));

  return (
    <AppShellFrame
      expanded={expanded}
      onToggleNav={toggleNav}
      onOpenPalette={() => setPaletteOpen(true)}
    >
      {ready.data && !ready.data.model.ok ? (
        <div className="px-4 pt-3">
          <OfflineModelBanner />
        </div>
      ) : null}
      <Outlet />
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </AppShellFrame>
  );
}
