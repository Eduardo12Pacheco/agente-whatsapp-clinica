import { apiLogin, postSimulator } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectScreenLayout } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

const P0001_PHONE = "+593 99 000 1001";

let server: ServerHandle;

async function createApproval(page: import("@playwright/test").Page) {
  await postSimulator(page, server, {
    phone: P0001_PHONE,
    name: "María Fernanda Ortiz Vera",
    text: "Hola, quiero consultar mis citas",
    scenario_id: "cancelacion_con_aprobacion",
  });
  await postSimulator(page, server, {
    phone: P0001_PHONE,
    text: "Mi cédula es la de mi registro",
    scenario_id: "cancelacion_con_aprobacion",
  });
  const third = await postSimulator(page, server, {
    phone: P0001_PHONE,
    text: "Quiero cancelar mi cita",
    scenario_id: "cancelacion_con_aprobacion",
  });
  expect(third.approval?.rule).toBe("cancel_lt_24h");
}

test.describe("audit", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21038 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("recepcion filters, inspects an event and has no verify/export controls", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await apiLogin(page, server);
    await createApproval(page);

    await page.goto(`${server.baseURL}/auditoria`);
    await expect(page.getByRole("heading", { name: "Auditoría" })).toBeVisible();
    await expect(page.getByText(/[\d.]+ eventos/).first()).toBeVisible();

    const eventFilter = page.getByLabel("Evento", { exact: true });
    await eventFilter.fill("approval.requested");
    await expect(page.getByText("approval.requested").first()).toBeVisible();
    await expect(page.getByText("seed.loaded")).toHaveCount(0);

    await page.getByText("approval.requested").first().click();
    await expect(page.getByText(/^Evento #\d+$/)).toBeVisible();
    await expect(page.getByText(/cancel_lt_24h/)).toBeVisible();

    await expect(page.getByRole("button", { name: "Verificar cadena" })).toHaveCount(0);
    await expect(page.getByText("Exportar CSV")).toHaveCount(0);

    await expectScreenLayout(page, { table: true });
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t18-auditoria-light.png", fullPage: true });
  });

  test("admin verifies the chain and can export CSV", async ({ browser }) => {
    const context = await browser.newContext();
    const page = await context.newPage();
    await apiLogin(page, server, "admin");
    await page.goto(`${server.baseURL}/auditoria`);
    await expect(page.getByText(/Cadena íntegra · [\d.]+ eventos/).first()).toBeVisible();

    await page.getByRole("button", { name: "Verificar cadena" }).click();
    await expect(page.getByText(/Cadena íntegra · [\d.]+ eventos/).first()).toBeVisible();
    const exportLink = page.getByRole("link", { name: "Exportar CSV" });
    await expect(exportLink).toBeVisible();
    const href = await exportLink.getAttribute("href");
    expect(href).toContain("/api/v1/audit/export.csv");
    const response = await page.request.get(`${server.baseURL}${href}`);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("text/csv");
    await context.close();
  });
});
