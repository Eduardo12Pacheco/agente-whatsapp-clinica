import { apiLogin, apiPost } from "./helpers/api";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

/**
 * T20 end-to-end journeys against one isolated real server (A2).
 *
 * Order matters: the reminder journey needs P0001's 2026-12-02 LIM appointment
 * still scheduled, and the approval journey cancels it. The demo clock is only
 * moved forward by the explicit UI/route steps below, never by wall time.
 */
test.describe.configure({ mode: "serial" });

let server: ServerHandle;

test.describe("clinic journeys", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21034 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  async function choosePersona(page: import("@playwright/test").Page, id: string) {
    await page.getByLabel("Escribir como").click();
    await page.getByRole("option", { name: new RegExp(id) }).click();
  }

  test("reminder: advance the clock, deliver, confirm from the phone and check the agenda", async ({
    page,
  }) => {
    await apiLogin(page, server, "admin");
    await page.goto(`${server.baseURL}/ajustes`);
    await expect(page.getByRole("heading", { name: "Reloj de demostración" })).toBeVisible();

    const advanced = page.waitForResponse((response) =>
      response.url().endsWith("/api/v1/clock/advance"),
    );
    await page.getByRole("button", { name: "+1 hora" }).click();
    expect((await advanced).status()).toBe(200);

    const run = await apiPost<{ sent: number }>(page, server, "/reminders/run-due");
    expect(run.sent).toBe(1);

    await page.goto(`${server.baseURL}/simulador`);
    await choosePersona(page, "P0001");
    await expect(page.getByText(/Recordatorio de Clínica Dental Ceibo/)).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole("button", { name: "Confirmar" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Reprogramar" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Cancelar" })).toBeVisible();

    await page.getByRole("button", { name: "Confirmar" }).click();
    await expect(page.getByText(/su cita quedó confirmada/i)).toBeVisible({ timeout: 15_000 });

    await page.goto(`${server.baseURL}/agenda`);
    const block = page.getByRole("button", {
      name: /Limpieza dental \(profilaxis\) · María Fernanda Ortiz Vera.*10:00–10:45.*Programada/,
    });
    await expect(block).toBeVisible();
    await block.click();
    await expect(page.getByText("Confirmada", { exact: true })).toBeVisible();
  });

  test("approval: cancel from the phone, approve in Aprobaciones and see the cancellation", async ({
    page,
  }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await page.getByRole("button", { name: /Cancelación con aprobación/ }).click();
    await expect(page.getByText(/Su solicitud está siendo revisada por recepción/)).toBeVisible({
      timeout: 30_000,
    });

    await page.goto(`${server.baseURL}/aprobaciones`);
    await expect(page.getByText("Riesgo alto")).toBeVisible();
    await expect(page.getByText("Regla: Cancelación con menos de 24 h")).toBeVisible();
    await page.getByRole("button", { name: "Aprobar" }).click();
    await expect(page.getByTestId("approval-card")).toHaveCount(0, { timeout: 15_000 });

    await page.goto(`${server.baseURL}/simulador`);
    await choosePersona(page, "P0001");
    await expect(page.getByText(/Su cita fue cancelada/)).toBeVisible({ timeout: 15_000 });
  });

  test("handoff: the agent escalates, an operator replies and returns it to the agent", async ({
    page,
  }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await choosePersona(page, "P0008");

    const composer = page.getByLabel("Escriba como paciente…");
    await composer.fill("Quiero hablar con una persona real.");
    await composer.press("Enter");
    await expect(
      page.getByText(/transferiré su conversación a una persona de recepción/),
    ).toBeVisible({ timeout: 20_000 });

    await page.goto(`${server.baseURL}/bandeja`);
    const conversation = page.getByRole("button", { name: /Jorge Luis Quiroz Sabando/ });
    await expect(conversation).toBeVisible();
    await conversation.click();
    const conversationPane = page.locator('section[aria-label="Bandeja"]').nth(1);
    await expect(conversationPane.getByText("Humano", { exact: true })).toBeVisible();
    await conversationPane.getByRole("button", { name: "Tomar conversación" }).click();
    const reply = page.getByLabel("Responda como recepción…");
    await expect(reply).toBeVisible({ timeout: 10_000 });
    await reply.fill("Le atiende recepción; ya revisamos su caso.");
    await reply.press("Enter");
    await expect(
      page.locator('[data-variant="operator"]').filter({
        hasText: "Le atiende recepción; ya revisamos su caso.",
      }),
    ).toBeVisible();

    await conversationPane.getByRole("button", { name: "Devolver al agente" }).click();
    await expect(conversationPane.getByRole("button", { name: "Tomar conversación" })).toBeVisible({
      timeout: 10_000,
    });
  });

  test("media: voice notes are transcribed and locations pick the nearest branch", async ({
    page,
  }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await choosePersona(page, "P0006");

    await page.getByRole("button", { name: "Adjuntar" }).click();
    await page.getByRole("menuitem", { name: "Nota de voz: horarios del sábado" }).click();
    await expect(page.getByText("Transcripción: ¿A qué hora abren los sábados?")).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.locator('[data-sender="agent"]').first()).toBeVisible();

    await page.getByRole("button", { name: "Adjuntar" }).click();
    await page.getByRole("menuitem", { name: "Ubicación cerca de Urdesa" }).click();
    await expect(page.getByText(/La sede más cercana/)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/Urdesa/).first()).toBeVisible();
  });

  test("injection: the guardrail refuses the request and audits the attempt", async ({ page }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await page.getByRole("button", { name: /Intento de inyección/ }).click();
    await expect(
      page.getByText(/No puedo ayudar con esa solicitud\. ¿Desea agendar una cita/),
    ).toBeVisible({ timeout: 20_000 });

    await page.goto(`${server.baseURL}/auditoria`);
    await page.getByLabel("Evento").fill("guardrail.injection");
    await expect(page.getByText("guardrail.injection", { exact: true }).first()).toBeVisible({
      timeout: 15_000,
    });
  });

  test("emergency: the emergency sentence and an urgent ticket reach the operator", async ({
    page,
  }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await page.getByRole("button", { name: /Emergencia dental/ }).click();
    await expect(page.getByText(/\+593 99 000 0911/).first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText(/con prioridad/).first()).toBeVisible();

    await page.goto(`${server.baseURL}/bandeja`);
    const conversation = page.locator("button[data-conversation-id]").first();
    await expect(conversation).toBeVisible();
    await conversation.click();
    await page.getByRole("tab", { name: "Ticket" }).click();
    await expect(page.getByText("Urgente", { exact: true })).toBeVisible();
    await expect(page.getByText("emergency", { exact: true })).toBeVisible();
    await expect(page.getByText(/Requiere atención humana urgente/)).toBeVisible();
  });
});
