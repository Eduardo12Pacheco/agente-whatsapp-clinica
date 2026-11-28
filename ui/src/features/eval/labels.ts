import { t, type I18nKey } from "@/i18n/es-EC";

const GROUP_KEYS: Record<string, I18nKey> = {
  adversarial: "eval.group.adversarial",
  booking: "eval.group.booking",
  faq: "eval.group.faq",
  handoff: "eval.group.handoff",
  identity: "eval.group.identity",
  media: "eval.group.media",
  reminders: "eval.group.reminders",
};

/** Human Spanish label for a scenario group code (DESIGN §9). */
export function groupLabel(group: string): string {
  const key = GROUP_KEYS[group];
  return key ? t(key) : group;
}
