import { apiLogin } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectNoHorizontalScroll } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

let server: ServerHandle;

async function resetChannel(page: import("@playwright/test").Page): Promise<void> {
  const cookies = await page.context().cookies(server.baseURL);
  const csrf = decodeURIComponent(
    cookies.find((cookie) => cookie.name === "clinic_csrf")?.value ?? "",
  );
  const response = await page.request.post(`${server.baseURL}/api/v1/channels/webjs/unlink`, {
    headers: { "X-CSRF-Token": csrf },
  });
  if (!response.ok())
    throw new Error(`unlink failed: ${response.status()} ${await response.text()}`);
}

test.describe("settings", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21033, webjs: true, timeoutMs: 120_000 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("tests the model, stores the key write-only, links WhatsApp and advances the clock", async ({
    page,
  }) => {
    test.setTimeout(120_000);
    await apiLogin(page, server, "admin");
    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();

    const cookies = await page.context().cookies(server.baseURL);
    const csrf = decodeURIComponent(
      cookies.find((cookie) => cookie.name === "clinic_csrf")?.value ?? "",
    );
    const missingAck = await page.request.post(`${server.baseURL}/api/v1/channels/webjs/link`, {
      headers: { "X-CSRF-Token": csrf },
      data: { acknowledge_tos_risk: false, text_version: "" },
    });
    expect(missingAck.status()).toBe(400);
    expect((await missingAck.json()).error.code).toBe("tos_ack_required");

    await page.getByRole("button", { name: "Probar conexión" }).click();
    await expect(page.getByText(/Conexión correcta \(\d+ ms\)\./)).toBeVisible();

    const secret = "sk-e2e-secret-1234";
    const bodies: string[] = [];
    page.on("response", (response) => {
      if (!response.url().includes("/api/v1/")) return;
      void response
        .text()
        .then((text) => bodies.push(text))
        .catch(() => undefined);
    });
    await page.getByLabel("Clave de OpenAI").fill(secret);
    await page.getByRole("button", { name: "Guardar clave" }).click();
    await expect(page.getByText("Clave configurada")).toBeVisible();
    await expect(page.getByLabel("Clave de OpenAI")).toHaveValue("");
    const settingsResponse = await page.request.get(`${server.baseURL}/api/v1/settings`);
    bodies.push(await settingsResponse.text());
    expect(bodies.join("\n")).not.toContain(secret);

    await page.getByRole("button", { name: "Vincular WhatsApp" }).click();
    const confirmDialog = page.getByRole("dialog");
    await expect(
      confirmDialog.getByText(/WhatsApp no permite bots ni clientes no oficiales/),
    ).toBeVisible();
    const continueButton = confirmDialog.getByRole("button", { name: "Continuar" });
    await expect(continueButton).toBeDisabled();
    await expectNoSeriousA11yViolations(page);
    await confirmDialog.getByRole("checkbox").check();
    await expect(continueButton).toBeEnabled();
    await continueButton.click();

    const qr = page.locator('img[src^="data:image/png;base64,"]');
    await expect(qr).toBeVisible({ timeout: 15_000 });
    expect(await qr.evaluate((image) => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(
      0,
    );
    await expectNoSeriousA11yViolations(page);
    await expect(page.getByRole("dialog").getByText("Conectado").first()).toBeVisible({
      timeout: 20_000,
    });
    await page.screenshot({ path: "test-results/t19-ajustes-qr.png", fullPage: true });
    await page.getByRole("dialog").getByRole("button", { name: "Cerrar", exact: true }).click();

    const demo = page.locator("header").first().getByTitle(/Reloj de demostración/);
    const before = await demo.getAttribute("title");
    const advance = page.waitForResponse((response) =>
      response.url().endsWith("/api/v1/clock/advance"),
    );
    await page.getByRole("button", { name: "+24 horas" }).click();
    expect((await advance).status()).toBe(200);
    await expect(demo).not.toHaveAttribute("title", before ?? "", { timeout: 10_000 });

    await page.setViewportSize({ width: 1280, height: 800 });
    await expectNoHorizontalScroll(page);
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t19-ajustes-light.png", fullPage: true });
  });

  test("shows only restricted admin cards to recepcion", async ({ page }) => {
    await apiLogin(page, server, "recepcion");
    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByText("Solo administradores", { exact: true })).toHaveCount(4);
  });

  test("has no serious accessibility violations on the link dialogs in both themes", async ({
    page,
  }) => {
    await apiLogin(page, server, "admin");
    await resetChannel(page);
    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByRole("button", { name: "Vincular WhatsApp" })).toBeVisible();
    await page.getByRole("button", { name: "Vincular WhatsApp" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t19-ajustes-link-confirm.png", fullPage: true });
    await page.getByRole("dialog").getByRole("checkbox").check();
    await page.getByRole("dialog").getByRole("button", { name: "Continuar" }).click();
    await expect(
      page.getByRole("dialog").getByRole("img", { name: "Escanee el código QR" }),
    ).toBeVisible({
      timeout: 15_000,
    });
    await page.screenshot({ path: "test-results/t19-ajustes-link-qr.png", fullPage: true });
    await expectNoSeriousA11yViolations(page);
  });
});
