import * as DropdownMenu from "@radix-ui/react-dropdown-menu";

import { IconButton } from "@/components/IconButton";
import { Paperclip } from "@/components/icons";
import { t } from "@/i18n/es-EC";

import type { MediaPresets } from "./useSimulatorChat";

/** Paperclip menu with the synthetic voice, file and location presets (D19). */
export function AttachmentMenu({
  presets,
  disabled,
  onSelect,
}: {
  presets?: MediaPresets;
  disabled?: boolean;
  onSelect: (kind: string, presetId: string) => void;
}) {
  const itemClass =
    "flex h-8 cursor-pointer items-center rounded px-2 type-small text-text outline-none data-[highlighted]:bg-[var(--surface-2)] data-[disabled]:opacity-50";
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <IconButton label={t("simulator.phone.attach")} disabled={disabled}>
          <Paperclip className="size-4" aria-hidden="true" />
        </IconButton>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          side="top"
          align="start"
          sideOffset={6}
          className="z-50 min-w-56 rounded-[var(--radius-input)] border border-[var(--border)] bg-[var(--surface)] p-1 shadow-[var(--shadow-2)]"
        >
          <DropdownMenu.Label className="px-2 py-1 type-label text-text-subtle">
            {t("simulator.attach.title")}
          </DropdownMenu.Label>
          <DropdownMenu.Separator className="my-1 h-px bg-[var(--border)]" />
          <DropdownMenu.Label className="px-2 py-1 type-caption text-text-muted">
            {t("simulator.attach.voice")}
          </DropdownMenu.Label>
          {presets?.voice.map((preset) => (
            <DropdownMenu.Item
              key={preset.id}
              className={itemClass}
              onSelect={() => onSelect("voice", preset.id)}
            >
              {preset.label}
            </DropdownMenu.Item>
          ))}
          <DropdownMenu.Separator className="my-1 h-px bg-[var(--border)]" />
          <DropdownMenu.Label className="px-2 py-1 type-caption text-text-muted">
            {t("simulator.attach.image")}
          </DropdownMenu.Label>
          {presets?.files.map((preset) => (
            <DropdownMenu.Item
              key={preset.id}
              className={itemClass}
              onSelect={() => onSelect(preset.kind, preset.id)}
            >
              {preset.label}
            </DropdownMenu.Item>
          ))}
          <DropdownMenu.Separator className="my-1 h-px bg-[var(--border)]" />
          <DropdownMenu.Label className="px-2 py-1 type-caption text-text-muted">
            {t("simulator.attach.location")}
          </DropdownMenu.Label>
          {presets?.location.map((preset) => (
            <DropdownMenu.Item
              key={preset.id}
              className={itemClass}
              onSelect={() => onSelect("location", preset.id)}
            >
              {preset.label}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
