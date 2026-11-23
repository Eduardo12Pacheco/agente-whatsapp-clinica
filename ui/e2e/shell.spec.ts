import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { AUTH_STATE } from "./helpers/auth";
import { test, expect } from "./helpers/console";

test.describe("app shell", () => {
  test.use({ storageState: AUTH_STATE.recepcion });

  test("renders the nav rail, top bar and active inbox route", async ({ page }) => {
    await page.goto("/bandeja");
    await expect(page.getByRole("navigation", { name: "Navegación principal" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Bandeja" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Buscar/ })).toBeVisible();
  });

  test("theme toggle switches data-theme and persists after reload without a flash", async ({ page }) => {
    await page.goto("/bandeja");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

    await page.addInitScript(() => {
      const state = window as unknown as { __themeSetWhileLoading: boolean };
      state.__themeSetWhileLoading = false;
      const observer = new MutationObserver(() => {
        if (document.documentElement.getAttribute("data-theme")) {
          state.__themeSetWhileLoading = document.readyState === "loading";
          observer.disconnect();
        }
      });
      observer.observe(document, { subtree: true, attributes: true, attributeFilter: ["data-theme"] });
    });
    await page.reload();
    await expect(
      page.evaluate(() => (window as unknown as { __themeSetWhileLoading: boolean }).__themeSetWhileLoading),
    ).resolves.toBe(true);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });

  test("Ctrl+K opens the palette and navigates", async ({ page }) => {
    await page.goto("/bandeja");
    await expect(page.getByRole("navigation", { name: "Navegación principal" })).toBeVisible();
    await page.keyboard.press("Control+K");
    const palette = page.getByPlaceholder("Buscar pantallas y acciones…");
    await expect(palette).toBeVisible();
    await page.getByRole("option", { name: "Aprobaciones" }).click();
    await expect(page).toHaveURL(/\/aprobaciones$/);
    await expect(page.getByRole("heading", { name: "Aprobaciones" })).toBeVisible();
  });

  test("Tab shows the focus ring on the first interactive element", async ({ page }) => {
    await page.goto("/bandeja");
    await expect(page.getByRole("navigation", { name: "Navegación principal" })).toBeVisible();
    let shadow = "none";
    for (let attempt = 0; attempt < 5 && shadow === "none"; attempt += 1) {
      await page.keyboard.press("Tab");
      shadow = await page.evaluate(() => {
        const element = document.activeElement as HTMLElement | null;
        return element ? getComputedStyle(element).boxShadow : "none";
      });
    }
    expect(shadow).not.toBe("none");
    expect(shadow.length).toBeGreaterThan(0);
  });

  test("shell has no serious axe violations in light and dark", async ({ page }) => {
    await page.goto("/bandeja");
    await expectNoSeriousA11yViolations(page);
  });
});
