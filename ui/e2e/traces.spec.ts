import { apiLogin } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectNoHorizontalScroll } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

let server: ServerHandle;

test.describe("traces", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21033 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("shows a booking run with timeline bars, collapsed JSON and redacted args", async ({
    page,
  }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await page.getByRole("button", { name: /Agendar con verificación/ }).click();
    await expect(page.getByText(/Fecha y hora:/)).toBeVisible({ timeout: 30_000 });

    await page.goto(`${server.baseURL}/trazas`);
    const run = page.getByRole("link", { name: /conv_/ }).first();
    await expect(run).toBeVisible({ timeout: 10_000 });
    await run.click();

    await expect(page.getByText("Entrada del mensaje", { exact: true })).toBeVisible();
    await expect(page.getByText("Modelo de lenguaje", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Herramienta", { exact: true }).first()).toBeVisible();
    await expect(page.getByText(/state fields updated/)).toHaveCount(0);

    const bars = page.locator('[data-testid="trace-duration-bar"]');
    await expect(bars.first()).toBeVisible();
    const widths = await bars.evaluateAll((nodes) =>
      nodes.map((node) => Number.parseFloat((node as HTMLElement).style.width)),
    );
    expect(Math.max(...widths)).toBeCloseTo(100, 5);

    await expect(page.locator("pre")).toHaveCount(0);
    await page.getByRole("button", { name: "JSON" }).first().click();
    await expect(page.locator("pre").first()).toBeVisible();

    expect(await page.content()).not.toMatch(/\b28\d{8}\b/);

    await page.setViewportSize({ width: 1280, height: 800 });
    await expectNoHorizontalScroll(page);
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t19-trazas-light.png", fullPage: true });
  });
});
