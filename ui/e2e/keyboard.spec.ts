import { apiLogin, apiPost } from "./helpers/api";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

/** T20 keyboard contract: focus order, Esc, Ctrl+K and j/k list navigation. */
test.describe.configure({ mode: "serial" });

const P0001_PHONE = "+593 99 000 1001";

let server: ServerHandle;

async function seed(page: import("@playwright/test").Page): Promise<void> {
  await apiLogin(page, server);
  await apiPost(page, server, "/channels/simulator/messages", {
    phone: P0001_PHONE,
    name: "María Fernanda Ortiz Vera",
    text: "Hola, quiero consultar mis citas",
    scenario_id: "cancelacion_con_aprobacion",
  });
  for (const text of ["Mi cédula es la de mi registro", "Quiero cancelar mi cita"]) {
    await apiPost(page, server, "/channels/simulator/messages", {
      phone: P0001_PHONE,
      text,
      scenario_id: "cancelacion_con_aprobacion",
    });
  }
}

test.describe("keyboard navigation", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21036 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("Tab reaches the nav before the main content and shows a focus ring", async ({ page }) => {
    await seed(page);
    await page.goto(`${server.baseURL}/bandeja`);
    await expect(page.getByRole("heading", { name: "Bandeja" }).first()).toBeVisible();
    await page.locator("body").click({ position: { x: 4, y: 4 } });

    let sawNav = false;
    let sawMain = false;
    let focusRing = false;
    for (let index = 0; index < 40 && !(sawNav && sawMain); index += 1) {
      await page.keyboard.press("Tab");
      const state = await page.evaluate(() => {
        const active = document.activeElement as HTMLElement | null;
        return {
          inNav: Boolean(active?.closest("nav")),
          inMain: Boolean(active?.closest("main")),
          shadow: active ? getComputedStyle(active).boxShadow : "none",
        };
      });
      if (state.inNav) {
        sawNav = true;
        if (state.shadow !== "none") focusRing = true;
      }
      if (state.inMain) sawMain = true;
      expect(sawMain && !sawNav).toBe(false);
    }
    expect(sawNav).toBe(true);
    expect(sawMain).toBe(true);
    expect(focusRing).toBe(true);
  });

  test("Esc closes the patient drawer and the command palette", async ({ page }) => {
    await seed(page);
    await page.goto(`${server.baseURL}/pacientes`);
    const first = page.locator("tbody tr").first();
    await expect(first).toBeVisible();
    await first.click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);

    await page.keyboard.press("Control+k");
    const palette = page.getByRole("dialog");
    await expect(palette.getByPlaceholder("Buscar pantallas y acciones…")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(palette).toHaveCount(0);
  });

  test("j/k move the inbox, approvals and patients lists", async ({ page }) => {
    await seed(page);

    await page.goto(`${server.baseURL}/bandeja`);
    await expect(page.locator("button[data-conversation-id]").first()).toBeVisible();
    await page.keyboard.press("j");
    const activeRow = page.locator('button[data-conversation-id][data-active="true"]');
    await expect(activeRow).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/bandeja\/conv_/);

    await page.goto(`${server.baseURL}/aprobaciones`);
    await expect(page.getByTestId("approval-card").first()).toBeVisible();
    await page.keyboard.press("j");
    await expect(page.locator('[data-testid="approval-card"][data-active="true"]')).toBeVisible();

    await page.goto(`${server.baseURL}/pacientes`);
    await expect(page.locator("tbody tr").first()).toBeVisible();
    await page.keyboard.press("j");
    await expect(page.locator('tbody tr[data-active="true"]')).toBeVisible();
  });
});
