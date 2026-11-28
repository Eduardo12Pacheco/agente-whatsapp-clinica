import { execFile } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

import type { Page } from "@playwright/test";

import { apiLogin, apiPost } from "./helpers/api";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

/** T20: DESIGN §8 screenshots (18) and the demo GIF recorded from the real UI. */
test.describe.configure({ mode: "serial" });

const run = promisify(execFile);
const REPO_ROOT = fileURLToPath(new URL("../../", import.meta.url));
const SHOTS = join(REPO_ROOT, "docs", "assets", "screenshots");
const P0001_PHONE = "+593 99 000 1001";
const P0002_PHONE = "+593 99 000 1002";

let server: ServerHandle;
let conversationId: string;
let runId: string;

test.use({
  storageState: { cookies: [], origins: [] },
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 2,
});

async function seedDemo(page: Page): Promise<void> {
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
  runId = ((await traces.json()) as { items: { run_id: string }[] }).items[0]?.run_id ?? "";
  expect(runId).not.toBe("");
}

async function choosePersona(page: Page, id: string): Promise<void> {
  await page.getByLabel("Escribir como").click();
  await page.getByRole("option", { name: new RegExp(id) }).click();
}

async function capture(page: Page, name: string): Promise<void> {
  for (const theme of ["light", "dark"] as const) {
    await page.evaluate((value) => {
      document.documentElement.setAttribute("data-theme", value);
      window.localStorage.setItem("clinic-theme", value);
    }, theme);
    await page.waitForTimeout(120);
    await page.screenshot({
      path: join(SHOTS, `${name}-${theme}.png`),
      animations: "disabled",
    });
  }
}

test.describe("screenshots and demo media", () => {
  test.beforeAll(async () => {
    server = await startServer({ port: 21033 });
    await mkdir(SHOTS, { recursive: true });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("@capture captures the nine main screens in light and dark", async ({ page }) => {
    test.setTimeout(180_000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await seedDemo(page);

    await page.goto(`${server.baseURL}/bandeja/${conversationId}`);
    await expect(page.getByText("María Fernanda Ortiz Vera").first()).toBeVisible();
    await expect(
      page
        .locator('[data-variant="patient"]')
        .filter({ hasText: "Hola, quiero consultar mis citas" }),
    ).toBeVisible();
    await capture(page, "bandeja");

    await page.goto(`${server.baseURL}/simulador`);
    await choosePersona(page, "P0001");
    await expect(page.getByTestId("phone-frame")).toBeVisible();
    await expect(page.locator('[data-sender="agent"]').first()).toBeVisible({ timeout: 15_000 });
    await capture(page, "simulador");

    await page.goto(`${server.baseURL}/aprobaciones`);
    await expect(page.getByTestId("approval-card").first()).toBeVisible();
    await capture(page, "aprobaciones");

    await page.goto(`${server.baseURL}/pacientes`);
    await expect(page.locator("tbody tr").first()).toBeVisible();
    await capture(page, "pacientes");

    await page.goto(`${server.baseURL}/agenda`);
    await expect(page.getByRole("heading", { name: "Agenda" })).toBeVisible();
    await capture(page, "agenda");

    await page.goto(`${server.baseURL}/auditoria`);
    await expect(page.getByText("Cadena íntegra").first()).toBeVisible();
    await capture(page, "auditoria");

    await page.goto(`${server.baseURL}/trazas/${runId}`);
    await expect(page.getByText("Entrada del mensaje", { exact: true })).toBeVisible();
    await capture(page, "trazas");

    await page.goto(`${server.baseURL}/evaluacion`);
    await expect(page.getByRole("heading", { name: "Tasa de éxito" })).toBeVisible();
    await capture(page, "evaluacion");

    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByRole("heading", { name: "Modelo" })).toBeVisible();
    await capture(page, "ajustes");
  });

  test("@capture records the booking and approval demo and builds the GIF", async ({ browser }) => {
    test.setTimeout(180_000);
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 2,
      recordVideo: {
        dir: join(REPO_ROOT, "ui", "test-results", "videos"),
        size: { width: 1440, height: 900 },
      },
    });
    const page = await context.newPage();
    try {
      await apiLogin(page, server);
      await page.goto(`${server.baseURL}/simulador`);
      await page.getByRole("button", { name: /Agendar con verificación/ }).click();
      await expect(page.getByText(/Fecha y hora:/)).toBeVisible({ timeout: 30_000 });

      await choosePersona(page, "P0001");
      await page.getByRole("button", { name: /Cancelación con aprobación/ }).click();
      await expect(page.getByText(/Su solicitud está siendo revisada/)).toBeVisible({
        timeout: 30_000,
      });

      await page.goto(`${server.baseURL}/aprobaciones`);
      await page.getByRole("button", { name: "Aprobar" }).click();
      await expect(page.getByTestId("approval-card")).toHaveCount(0, { timeout: 15_000 });

      await page.goto(`${server.baseURL}/simulador`);
      await choosePersona(page, "P0001");
      await expect(page.getByText(/Su cita fue cancelada/)).toBeVisible({ timeout: 15_000 });
    } finally {
      await context.close();
    }

    const video = page.video();
    expect(video).not.toBeNull();
    const raw = join(REPO_ROOT, "ui", "test-results", "demo-raw.webm");
    await video!.saveAs(raw);
    await run(
      "bash",
      ["scripts/make_gif.sh", "ui/test-results/demo-raw.webm", "docs/assets/demo.gif"],
      {
        cwd: REPO_ROOT,
      },
    );
  });
});
