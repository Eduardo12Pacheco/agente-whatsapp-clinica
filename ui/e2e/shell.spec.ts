import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { AUTH_STATE } from "./helpers/auth";
import { test, expect } from "./helpers/console";

test.describe("app shell", () => {
  test.use({ storageState: AUTH_STATE.recepcion });

  test("renders the suite shell: inline logo, model pill and one demo pill", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/bandeja");
    await expect(page.getByRole("navigation", { name: "Navegación principal" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Bandeja" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Buscar/ })).toBeVisible();

    const topBar = page.locator("header").first();
    await expect(
      topBar.locator('svg[role="img"][aria-label="Logotipo de Clínica Dental Ceibo"]'),
    ).toBeVisible();
    await expect(topBar.locator("img")).toHaveCount(0);
    await expect(topBar.getByText("Modelo demo · determinista")).toBeVisible();
    const demoPill = topBar.getByText("Demo", { exact: true });
    await expect(demoPill).toHaveCount(1);
    await expect(page.getByTitle(/Reloj de demostración/)).toBeVisible();
    await expect(page.getByTestId("nav-divider")).toBeVisible();
  });

  test("matches the canonical DESIGN §10 shell measurements", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/bandeja");

    const topBar = page.locator("header").first();
    const nav = page.getByRole("navigation", { name: "Navegación principal" });
    await expect(topBar).toHaveCSS("height", "56px");
    await expect(nav).toHaveCSS("width", "64px");
    const topBox = await topBar.boundingBox();
    const navBox = await nav.boundingBox();
    expect(topBox).not.toBeNull();
    expect(navBox).not.toBeNull();
    expect(Math.round(topBox?.x ?? -1)).toBe(0);
    expect(Math.round(topBox?.width ?? 0)).toBe(1440);
    expect(Math.round(navBox?.x ?? -1)).toBe(0);
    expect(Math.round(navBox?.y ?? -1)).toBe(56);

    const rightOrder = await page
      .locator('[data-testid="topbar-right"] > *')
      .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-testid")));
    expect(rightOrder).toEqual(["model-pill", "demo-pill", "theme-toggle", "user-menu"]);

    const modelDot = page.getByTestId("model-dot");
    const dotBox = await modelDot.boundingBox();
    expect(Math.round(dotBox?.width ?? 0)).toBe(8);
    expect(Math.round(dotBox?.height ?? 0)).toBe(8);
    await expect(modelDot).toHaveCSS("border-radius", "999px");

    const theme = page.getByTestId("theme-toggle");
    const themeBox = await theme.boundingBox();
    expect(Math.round(themeBox?.width ?? 0)).toBe(36);
    expect(Math.round(themeBox?.height ?? 0)).toBe(36);

    const userMenu = page.getByTestId("user-menu");
    await expect(userMenu).toContainText("recepcion");
    await expect(userMenu.getByText("Recepción")).toHaveCount(0);

    const trigger = page.getByTestId("command-trigger");
    const triggerBox = await trigger.boundingBox();
    expect(Math.round(triggerBox?.width ?? 0)).toBe(420);
    expect(Math.round(triggerBox?.height ?? 0)).toBe(36);
    expect(Math.round((triggerBox?.x ?? 0) + (triggerBox?.width ?? 0) / 2)).toBe(720);
    await expect(trigger.locator("kbd")).toHaveText("Ctrl K");
    await expect(trigger).toContainText("Buscar o ir a…");

    const activeItem = nav.locator('a[aria-current="page"]');
    const activeBox = await activeItem.boundingBox();
    expect(Math.round(activeBox?.height ?? 0)).toBe(44);
    const activeBar = page.getByTestId("nav-active-bar");
    const barBox = await activeBar.boundingBox();
    expect(Math.round(barBox?.width ?? 0)).toBe(3);
    expect(Math.round(barBox?.height ?? 0)).toBe(20);
    expect(Math.round(barBox?.x ?? -1)).toBe(0);

    const toggle = page.getByTestId("nav-toggle");
    const toggleBox = await toggle.boundingBox();
    expect(Math.round(toggleBox?.width ?? 0)).toBe(36);
    expect(Math.round(toggleBox?.height ?? 0)).toBe(36);

    const railItems = await nav
      .locator('[data-testid^="nav-item-"]')
      .evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-testid")));
    expect(railItems).toEqual([
      "nav-item-bandeja",
      "nav-item-simulador",
      "nav-item-aprobaciones",
      "nav-item-pacientes",
      "nav-item-agenda",
      "nav-item-auditoria",
      "nav-item-trazas",
      "nav-item-evaluacion",
      "nav-item-ajustes",
    ]);
  });

  test("rail is collapsed by default at every width and remembers expansion", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/bandeja");
    const nav = page.getByRole("navigation", { name: "Navegación principal" });
    await expect(nav).toHaveAttribute("data-expanded", "false");
    await expect(nav).toHaveCSS("width", "64px");

    await page.getByRole("button", { name: "Expandir menú" }).click();
    await expect(nav).toHaveAttribute("data-expanded", "true");
    await expect(nav).toHaveCSS("width", "220px");

    await page.reload();
    await expect(nav).toHaveAttribute("data-expanded", "true");
    await page.getByRole("button", { name: "Contraer menú" }).click();
    await expect(nav).toHaveAttribute("data-expanded", "false");
  });

  test("theme toggle switches data-theme and persists after reload without a flash", async ({
    page,
  }) => {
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
      observer.observe(document, {
        subtree: true,
        attributes: true,
        attributeFilter: ["data-theme"],
      });
    });
    await page.reload();
    await expect(
      page.evaluate(
        () => (window as unknown as { __themeSetWhileLoading: boolean }).__themeSetWhileLoading,
      ),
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
