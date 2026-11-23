import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Outlet } from "react-router";

import { connectEventStream } from "@/api/sse";
import { AppShellFrame } from "./AppShellFrame";
import { CommandPalette } from "./CommandPalette";
import { OfflineModelBanner } from "./OfflineModelBanner";

import { useReady } from "@/api/queries";
import { useCommandPaletteHotkey } from "@/lib/hooks";

/** Authenticated shell: nav rail, top bar, palette, SSE and the routed screen. */
export function AppShell() {
  const queryClient = useQueryClient();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [expanded, setExpanded] = useState(() =>
    typeof window === "undefined" ? false : window.matchMedia("(min-width: 1440px)").matches,
  );
  const ready = useReady();

  useEffect(() => {
    const disconnect = connectEventStream(queryClient);
    return disconnect;
  }, [queryClient]);

  useCommandPaletteHotkey(() => setPaletteOpen((open) => !open));

  return (
    <AppShellFrame
      expanded={expanded}
      onToggleNav={() => setExpanded((value) => !value)}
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
