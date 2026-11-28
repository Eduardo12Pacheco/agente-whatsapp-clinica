import { Moon, Sun } from "./icons";
import { IconButton } from "./IconButton";

import { t } from "@/i18n/es-EC";
import { useTheme } from "@/lib/theme";

/** Theme toggle that persists to localStorage and keeps the top bar compact. */
export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const label = theme === "dark" ? t("theme.switchToLight") : t("theme.switchToDark");
  return (
    <IconButton label={label} onClick={toggleTheme} data-testid="theme-toggle" className="border-0">
      {theme === "dark" ? (
        <Sun className="size-[18px]" aria-hidden="true" />
      ) : (
        <Moon className="size-[18px]" aria-hidden="true" />
      )}
    </IconButton>
  );
}
