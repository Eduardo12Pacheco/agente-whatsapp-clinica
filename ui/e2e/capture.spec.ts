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
const P0003_PHONE = "+593 99 000 1003";
const P0004_PHONE = "+593 99 000 1004";
const P0007_PHONE = "+593 99 000 1007";

let server: ServerHandle;
let conversationId: string;
let runId: string;

test.use({
  storageState: { cookies: [], origins: [] },
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 2,
});

type ConversationRow = {
  id: string;
  status: string;
  last_activity_at: string;
};

async function sendSimulator(
  page: Page,
  payload: {
    phone: string;
    name: string;
    text: string;
    scenarioId?: string;
  },
): Promise<{ conversation_id: string }> {
  return apiPost<{ conversation_id: string }>(
    page,
    server,
    "/channels/simulator/messages",
    {
      phone: payload.phone,
      name: payload.name,
      text: payload.text,
      scenario_id: payload.scenarioId ?? null,
    },
  );
}

async function advanceClock(page: Page, minutes: number): Promise<void> {
  await apiPost(page, server, "/clock/advance", { minutes });
}

/** Five realistic conversations with distinct states and timestamps (T31/WP-9). */
async function seedDemo(page: Page): Promise<void> {
  await apiLogin(page, server, "admin");

  await sendSimulator(page, {
    phone: P0007_PHONE,
    name: "Daniela Beatriz Espinoza Mora",
    text: "Hola, ¿cuánto cuesta una limpieza dental?",
    scenarioId: "demo_faq",
  });

  await advanceClock(page, 25);
  await sendSimulator(page, {
    phone: P0003_PHONE,
    name: "Lucía Alejandra Zambrano Pin",
    text: "Tengo sangrado abundante y no para de sangrar",
    scenarioId: "emergencia",
  });

  await advanceClock(page, 35);
  for (const text of ["Intento de verificación 1", "Intento de verificación 2", "Intento 3"]) {
    await sendSimulator(page, {
      phone: P0004_PHONE,
      name: "Diego Armando Cedeño Intriago",
      text,
      scenarioId: "demo_lockout",
    });
  }

  await advanceClock(page, 30);
  for (const [index, text] of [
    "Hola, quiero agendar una limpieza dental",
    "¿Cuáles son los horarios disponibles?",
    "Mi cédula es la de mi registro",
    "Sí, confirmo",
  ].entries()) {
    await sendSimulator(page, {
      phone: P0002_PHONE,
      name: "Carlos Andrés Mejía Loor",
      text,
      scenarioId: index === 0 ? "agendar_con_verificacion" : undefined,
    });
  }

  await advanceClock(page, 30);
  const first = await sendSimulator(page, {
    phone: P0001_PHONE,
    name: "María Fernanda Ortiz Vera",
    text: "Hola, quiero consultar mis citas",
    scenarioId: "cancelacion_con_aprobacion",
  });
  conversationId = first.conversation_id;
  for (const text of ["Mi cédula es la de mi registro", "Quiero cancelar mi cita"]) {
    await sendSimulator(page, {
      phone: P0001_PHONE,
      name: "María Fernanda Ortiz Vera",
      text,
      scenarioId: "cancelacion_con_aprobacion",
    });
  }

  const list = await page.request.get(`${server.baseURL}/api/v1/conversations?limit=100`);
  const rows = ((await list.json()) as { items: ConversationRow[] }).items;
  expect(rows.length).toBeGreaterThanOrEqual(5);
  const statuses = new Set(rows.map((row) => row.status));
  for (const status of ["bot", "human", "pending_approval", "locked"]) {
    expect(statuses).toContain(status);
  }
  expect(new Set(rows.map((row) => row.last_activity_at)).size).toBeGreaterThanOrEqual(4);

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
    // Switch through the real toggle so React state, the DOM attribute and the
    // toggle icon stay in sync; setting data-theme directly left a stale icon.
    const toggle = page.getByTestId("theme-toggle");
    const current = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
    if (current !== theme) {
      if (await toggle.count()) {
        await toggle.click();
        await page.mouse.move(0, 0);
      } else {
        await page.evaluate((value) => {
          document.documentElement.setAttribute("data-theme", value);
          window.localStorage.setItem("clinic-theme", value);
        }, theme);
      }
    }
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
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

    const simulatorServer = await startServer({ port: 21039 });
    try {
      await apiLogin(page, simulatorServer, "admin");
      await page.goto(`${simulatorServer.baseURL}/simulador`);
      await choosePersona(page, "P0001");
      await expect(page.getByTestId("phone-frame")).toBeVisible();
      await page.getByRole("button", { name: /Cancelación con aprobación/ }).click();
      await expect(page.getByText(/Su solicitud está siendo revisada/)).toBeVisible({
        timeout: 30_000,
      });
      await expect(page.getByTestId("simulator-countdown-ring")).toBeVisible();
      await expect(page.getByTestId("operator-events")).toBeVisible();
      await expect(page.getByTestId("operator-events")).not.toHaveText(/Sin eventos/);
      await capture(page, "simulador");
    } finally {
      await simulatorServer.stop();
    }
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
