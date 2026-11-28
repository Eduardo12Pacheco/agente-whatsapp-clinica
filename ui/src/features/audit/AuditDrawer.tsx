import { Drawer } from "@/components/Drawer";
import { t } from "@/i18n/es-EC";
import { auditEventLabel } from "@/lib/labels";

import type { AuditEntry } from "./queries";

function Code({ children }: { children: string }) {
  return (
    <code className="block break-all rounded-[var(--radius-input)] bg-[var(--surface-2)] p-2 type-mono text-text">
      {children}
    </code>
  );
}

/** Audit event drawer with redacted JSON details and chain hashes (S64). */
export function AuditDrawer({
  entry,
  open,
  onOpenChange,
}: {
  entry: AuditEntry | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      title={entry ? t("audit.drawerTitle", { seq: entry.seq }) : t("pages.auditoria.title")}
      description={entry ? auditEventLabel(entry.event) : undefined}
    >
      {entry ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <span className="type-caption text-text-subtle">{t("audit.col.event")}</span>
            <span className="font-mono type-small text-text">{entry.event}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="type-caption text-text-subtle">{t("audit.details")}</span>
            <Code>{JSON.stringify(entry.details, null, 2)}</Code>
          </div>
          <div className="flex flex-col gap-1">
            <span className="type-caption text-text-subtle">{t("audit.target")}</span>
            <span className="type-small text-text">{entry.target ?? "—"}</span>
          </div>
          <div className="flex flex-col gap-1">
            <span className="type-caption text-text-subtle">{t("audit.prevHash")}</span>
            <Code>{entry.prev_hash}</Code>
          </div>
          <div className="flex flex-col gap-1">
            <span className="type-caption text-text-subtle">{t("audit.hash")}</span>
            <Code>{entry.hash}</Code>
          </div>
        </div>
      ) : null}
    </Drawer>
  );
}
