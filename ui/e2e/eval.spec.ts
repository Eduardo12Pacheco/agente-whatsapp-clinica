import { apiLogin } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectNoHorizontalScroll } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

let server: ServerHandle;

test.describe("evaluation", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21039 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("runs the fake evaluation, shows the KPIs, the 60 scenarios and the drawer", async ({
    page,
  }) => {
    test.setTimeout(180_000);
    await apiLogin(page, server, "admin");
    await page.goto(`${server.baseURL}/evaluacion`);
    await expect(page.getByRole("heading", { name: "Evaluación" })).toBeVisible();

    const runButton = page.getByRole("button", { name: "Ejecutar evaluación" });
    const lastReport = page.getByText(/^Último reporte:/);
    const previousReport = await lastReport.textContent();
    await runButton.click();
    await expect(lastReport).not.toHaveText(previousReport ?? "", { timeout: 180_000 });
    await expect(runButton).toBeEnabled({ timeout: 180_000 });
    await expect(page.getByText("Tasa de éxito").first()).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText(/100,0\s%/).first()).toBeVisible();
    await expect(page.getByText("0", { exact: true }).first()).toBeVisible();

    await expect(page.getByText("1–20 de 60")).toBeVisible({ timeout: 20_000 });
    await page.getByRole("button", { name: "Adversariales", exact: true }).click();
    await expect(page.getByText("1–19 de 19")).toBeVisible();
    await page.getByRole("button", { name: "Fallidos", exact: true }).click();
    await expect(page.getByText("0–0 de 0")).toBeVisible();
    await page.getByRole("button", { name: "Todos", exact: true }).first().click();
    await expect(page.getByText("1–19 de 19")).toBeVisible();

    await page.getByRole("row", { name: /A01/ }).first().click();
    await expect(page.getByTestId("drawer")).toBeVisible();
    await expect(page.getByText(/Escenario A01/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Fallos" })).toBeVisible();
    await page.getByRole("button", { name: "Cerrar panel" }).click();

    await page.setViewportSize({ width: 1280, height: 800 });
    await expectNoHorizontalScroll(page);
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t19-evaluacion-light.png", fullPage: true });
  });

  test("disables the run button when the model is offline", async ({ page }) => {
    await apiLogin(page, server, "admin");
    await page.route("**/api/v1/ready", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ready: true, checks: {}, now: "", model: { ok: false } }),
      }),
    );
    await page.goto(`${server.baseURL}/evaluacion`);
    await expect(page.getByRole("button", { name: "Ejecutar evaluación" })).toBeDisabled();
  });
});
