import { apiLogin, apiPost } from "./helpers/api";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

/** T20 visual regression for four key screens (Linux, 0.2 % threshold). */
test.describe.configure({ mode: "serial" });

const P0001_PHONE = "+593 99 000 1001";

let server: ServerHandle;
let conversationId: string;

test.use({ storageState: { cookies: [], origins: [] }, viewport: { width: 1440, height: 900 } });

async function scrollConversationToBottom(page: import("@playwright/test").Page): Promise<void> {
  const pane = page.locator('section[data-pane="true"][aria-label="Bandeja"]').nth(1);
  await pane.locator('div[tabindex="0"]').evaluate((element) => {
    element.scrollTop = element.scrollHeight;
  });
}

async function waitForPaint(page: import("@playwright/test").Page): Promise<void> {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
    );
  });
}

test.describe("visual regression", () => {
  test.beforeAll(async () => {
    server = await startServer({ port: 21037 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("keeps bandeja, simulador, aprobaciones and ajustes stable", async ({ page }) => {
    test.skip(process.platform !== "linux", "visual baselines are Linux-only");
    test.setTimeout(120_000);
    await apiLogin(page, server, "admin");
    const first = await apiPost<{ conversation_id: string }>(
      page,
      server,
      "/channels/simulator/messages",
      {
        phone: P0001_PHONE,
        name: "María Fernanda Ortiz Vera",
        text: "Hola, quiero consultar mis citas",
        scenario_id: "cancelacion_con_aprobacion",
      },
    );
    conversationId = first.conversation_id;
    for (const text of ["Mi cédula es la de mi registro", "Quiero cancelar mi cita"]) {
      await apiPost(page, server, "/channels/simulator/messages", {
        phone: P0001_PHONE,
        text,
        scenario_id: "cancelacion_con_aprobacion",
      });
    }

    await page.goto(`${server.baseURL}/bandeja/${conversationId}`);
    await expect(page.getByText("María Fernanda Ortiz Vera").first()).toBeVisible();
    await expect(
      page
        .locator('[data-variant="patient"]')
        .filter({ hasText: "Hola, quiero consultar mis citas" }),
    ).toBeVisible();
    await scrollConversationToBottom(page);
    await waitForPaint(page);
    await expect(page).toHaveScreenshot("bandeja.png", {
      maxDiffPixelRatio: 0.002,
      animations: "disabled",
      mask: [page.locator("[data-volatile]")],
    });

    await page.goto(`${server.baseURL}/simulador`);
    await page.getByLabel("Escribir como").click();
    await page.getByRole("option", { name: /P0001/ }).click();
    await expect(page.locator('[data-sender="agent"]').first()).toBeVisible({ timeout: 15_000 });
    await waitForPaint(page);
    await expect(page).toHaveScreenshot("simulador.png", {
      maxDiffPixelRatio: 0.002,
      animations: "disabled",
      mask: [page.locator("[data-volatile]")],
    });

    await page.goto(`${server.baseURL}/aprobaciones`);
    await expect(page.getByTestId("approval-card").first()).toBeVisible();
    await expect(page.getByText("María Fernanda Ortiz Vera").first()).toBeVisible();
    await waitForPaint(page);
    await expect(page).toHaveScreenshot("aprobaciones.png", {
      maxDiffPixelRatio: 0.002,
      animations: "disabled",
      mask: [page.locator("[data-volatile]")],
    });

    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByRole("heading", { name: "Modelo" })).toBeVisible();
    await waitForPaint(page);
    await expect(page).toHaveScreenshot("ajustes.png", {
      maxDiffPixelRatio: 0.002,
      animations: "disabled",
      mask: [page.locator("[data-volatile]")],
    });
  });
});
