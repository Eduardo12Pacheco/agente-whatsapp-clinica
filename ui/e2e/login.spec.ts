import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { readCredentials } from "./helpers/server";

test.describe("login", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("wrong password shows the error banner", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Usuario").fill("recepcion");
    await page.getByLabel("Contraseña").fill("clave-incorrecta");
    await page.getByRole("button", { name: "Ingresar" }).click();
    await expect(page.getByRole("alert")).toContainText("Usuario o contraseña incorrectos.");
  });

  test("recepcion demo user lands on the inbox", async ({ page }) => {
    const credentials = await readCredentials();
    await page.goto("/login");
    await page.getByLabel("Usuario").fill(credentials.recepcion.username);
    await page.getByLabel("Contraseña").fill(credentials.recepcion.password);
    await page.getByRole("button", { name: "Ingresar" }).click();
    await expect(page).toHaveURL(/\/bandeja$/);
    await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
  });

  test("unauthenticated visit to /pacientes redirects to /login", async ({ page }) => {
    await page.goto("/pacientes");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("theme is applied before first paint", async ({ page }) => {
    await page.addInitScript(() => {
      const state = window as unknown as { __themeSetWhileLoading: boolean };
      state.__themeSetWhileLoading = false;
      const observer = new MutationObserver(() => {
        if (document.documentElement.getAttribute("data-theme")) {
          state.__themeSetWhileLoading = document.readyState === "loading";
          observer.disconnect();
        }
      });
      observer.observe(document, {
        subtree: true,
        attributes: true,
        attributeFilter: ["data-theme"],
      });
    });
    await page.goto("/login");
    await expect
      .poll(() =>
        page.evaluate(
          () => (window as unknown as { __themeSetWhileLoading: boolean }).__themeSetWhileLoading,
        ),
      )
      .toBe(true);
    await expect(page.locator("html")).toHaveAttribute("data-theme", /light|dark/);
  });

  test("login screen has no serious axe violations in light and dark", async ({ page }) => {
    await page.goto("/login");
    await expectNoSeriousA11yViolations(page);
  });
});
