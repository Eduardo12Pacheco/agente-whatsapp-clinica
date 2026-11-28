import { apiLogin, postSimulator } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectScreenLayout } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

const P0002_PHONE = "+593 99 000 1002";

let server: ServerHandle;

test.describe("agenda", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21037 });
    const credentials = server.credentials.recepcion;
    const login = await fetch(`${server.baseURL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credentials),
    });
    if (!login.ok) throw new Error(`agenda login failed: ${login.status}`);
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("shows the P0001 block at 144 px, holidays, shading and conversation links", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await apiLogin(page, server);

    await page.goto(`${server.baseURL}/agenda`);
    const p0001Block = page.getByRole("button", {
      name: /Limpieza dental \(profilaxis\) · María Fernanda Ortiz Vera.*10:00–10:45.*Programada/,
    });
    await expect(p0001Block).toBeVisible();
    expect(await p0001Block.evaluate((element) => parseFloat(element.style.top))).toBeCloseTo(
      144,
      0,
    );

    await expectScreenLayout(page);
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t18-agenda-light.png", fullPage: true });

    await p0001Block.click();
    await expect(page.getByText("Servicio", { exact: true })).toBeVisible();
    await expect(page.getByText("Limpieza dental (profilaxis)", { exact: true })).toBeVisible();
    const noConversation = page.getByRole("button", { name: "Abrir conversación" });
    await expect(noConversation).toBeDisabled();
    await page.keyboard.press("Escape");

    await postSimulator(page, server, {
      phone: P0002_PHONE,
      name: "Carlos Andrés Mejía Loor",
      text: "Hola, quiero agendar una limpieza dental",
      scenario_id: "agendar_con_verificacion",
    });
    await postSimulator(page, server, {
      phone: P0002_PHONE,
      text: "¿Cuáles son los horarios disponibles?",
      scenario_id: "agendar_con_verificacion",
    });
    await postSimulator(page, server, {
      phone: P0002_PHONE,
      text: "Mi cédula es la de mi registro",
      scenario_id: "agendar_con_verificacion",
    });
    await postSimulator(page, server, {
      phone: P0002_PHONE,
      text: "Sí, confirmo",
      scenario_id: "agendar_con_verificacion",
    });

    await page.reload();
    const bookedBlock = page.getByRole("button", {
      name: /Limpieza dental \(profilaxis\) · Carlos Andrés Mejía Loor.*\d{2}:\d{2}–\d{2}:\d{2}.*Programada/,
    });
    await expect(bookedBlock).toBeVisible();
    await bookedBlock.click();
    await expect(page.getByRole("link", { name: "Abrir conversación" })).toBeVisible();
    await page.keyboard.press("Escape");

    await page.goto(`${server.baseURL}/agenda?week=2026-12-21`);
    await expect(page.getByText("Feriado")).toBeVisible();

    await page.goto(`${server.baseURL}/agenda`);
    await page.getByLabel("Profesional").click();
    await page.getByRole("option", { name: /D03/ }).click();
    await expect(page.getByTestId("closed-2026-11-30")).toBeVisible();
    await expect(page.getByTestId("closed-2026-12-02")).toBeVisible();
    await expect(page.getByTestId("closed-2026-12-04")).toBeVisible();
    await expect(page.getByTestId("closed-2026-12-01")).toHaveCount(0);
    await expect(page.getByTestId("closed-2026-12-03")).toHaveCount(0);
  });
});
