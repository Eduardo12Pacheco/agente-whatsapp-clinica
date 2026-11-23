import type { ReactNode } from "react";

import { NavRail } from "./NavRail";
import { TopBar } from "./TopBar";

/** Layout frame shared by the shell and its tests. */
export function AppShellFrame({
  expanded,
  onToggleNav,
  onOpenPalette,
  children,
  counts,
}: {
  expanded: boolean;
  onToggleNav: () => void;
  onOpenPalette: () => void;
  children: ReactNode;
  counts?: { inbox?: number; approvals?: number };
}) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <TopBar onOpenPalette={onOpenPalette} />
      <div className="flex min-h-0 flex-1">
        <NavRail expanded={expanded} onToggle={onToggleNav} counts={counts} />
        <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">{children}</main>
      </div>
    </div>
  );
}
