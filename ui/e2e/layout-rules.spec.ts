import { apiLogin, apiPost } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectDesignRules } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

/** T20 layout rules (DESIGN §6) and the full-route accessibility sweep. */
test.describe.configure({ mode: "serial", timeout: 180_000 });

const P0001_PHONE = "+593 99 000 1001";
const P0002_PHONE = "+593 99 000 1002";

let server: ServerHandle;
let conversationId: string;
let runId: string;

async function seedDemoData(page: import("@playwright/test").Page): Promise<void> {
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

  for (const [index, text] of [
    "Hola, quiero agendar una limpieza dental",
    "¿Cuáles son los horarios disponibles?",
    "Mi cédula es la de mi registro",
    "Sí, confirmo",
  ].entries()) {
    await apiPost(page, server, "/channels/simulator/messages", {
      phone: P0002_PHONE,
      name: "Carlos Andrés Mejía Loor",
      text,
      scenario_id: index === 0 ? "agendar_con_verificacion" : null,
    });
  }

  const traces = await page.request.get(`${server.baseURL}/api/v1/traces`);
  const payload = (await traces.json()) as { items: { run_id: string }[] };
  runId = payload.items[0]?.run_id ?? "";
  expect(runId).not.toBe("");
}

function routes(): string[] {
  return [
    `/bandeja/${conversationId}`,
    "/simulador",
    "/aprobaciones",
    "/pacientes",
    "/agenda",
    "/auditoria",
    `/trazas/${runId}`,
    "/evaluacion",
    "/ajustes",
  ];
}

test.describe("layout and accessibility sweep", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21035 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("every main screen obeys the DESIGN §6 layout rules at 1280×800", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await seedDemoData(page);

    for (const route of routes()) {
      await page.goto(`${server.baseURL}${route}`);
      await page.waitForLoadState("networkidle");
      await expect(page.locator("main header").first()).toBeVisible();
      const topBar = page.locator("header").first();
      await expect(
        topBar.locator('svg[role="img"][aria-label="Logotipo de Clínica Dental Ceibo"]'),
      ).toBeVisible();
      await expect(topBar.getByText("Modelo demo · determinista")).toBeVisible();
      await expect(page.getByRole("navigation", { name: "Navegación principal" })).toHaveAttribute(
        "data-expanded",
        "false",
      );
      await expect(page.getByTestId("nav-divider")).toBeVisible();
      expect(await page.evaluate(() => location.pathname)).toBe(route.split("?")[0]);
      await expectDesignRules(page);
    }
  });

  test("every route passes axe in light and dark with data present", async ({ page }) => {
    await seedDemoData(page);
    for (const route of routes()) {
      await page.goto(`${server.baseURL}${route}`);
      await page.waitForLoadState("networkidle");
      await expectNoSeriousA11yViolations(page);
    }
  });
});
