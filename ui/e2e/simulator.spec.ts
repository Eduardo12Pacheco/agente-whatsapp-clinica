import { apiLogin } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

let server: ServerHandle;

test.describe("whatsapp simulator", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21035 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test.beforeEach(async ({ page }) => {
    await apiLogin(page, server);
    await page.goto(`${server.baseURL}/simulador`);
    await expect(page.getByTestId("phone-frame")).toBeVisible();
  });

  test("plays the booking scenario and shows the verification in the operator panel", async ({
    page,
  }) => {
    await page.getByRole("button", { name: /Agendar con verificación/ }).click();
    await expect(page.getByText(/Fecha y hora:/)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("Verificado · P0002")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Cadena de decisión" })).toBeVisible();
    const ribbon = page.getByTestId("operator-decision-compact").first();
    await expect(ribbon).toBeVisible();
    await expect(ribbon).toContainText("Guard ✓");
    const toolChip = ribbon.getByRole("link", { name: /1 herramienta/ });
    await expect(toolChip).toHaveAttribute("title", /Agendar cita/);
    await expect(page.getByText(/Herramienta Agendar cita: permitido/).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Abrir en Bandeja" })).toBeVisible();
  });

  test("shows the live decision chain and approves an inline request", async ({ page }) => {
    await page.getByRole("button", { name: /Cancelación con aprobación/ }).click();
    const card = page.getByTestId("simulator-approval");
    await expect(card).toBeVisible({ timeout: 30_000 });
    await expect(card.getByText("Aprobación pendiente")).toBeVisible();
    await expect(card.getByText(/Cancelación con menos de 24 h/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Cadena de decisión" })).toBeVisible();
    const ribbon = page.getByTestId("operator-decision-compact").first();
    await expect(ribbon).toBeVisible();
    const toolChip = ribbon.getByRole("link", { name: /herramientas?$/ });
    await expect(toolChip).toHaveAttribute("title", /Cancelar cita/);
    await expect(page.getByText(/Herramienta Cancelar cita: aprobación/).first()).toBeVisible();
    await expect(page.getByText("Sin eventos todavía.")).toHaveCount(0);

    await card.getByRole("button", { name: "Aprobar" }).click();
    await expect(page.getByTestId("simulator-approval")).toHaveCount(0, {
      timeout: 15_000,
    });
    await expect(page.getByText(/Su cita fue cancelada/)).toBeVisible({ timeout: 15_000 });
  });

  test("voice and location presets produce patient bubbles and answers", async ({ page }) => {
    await page.getByLabel("Escribir como").click();
    await page.getByRole("option", { name: /P0006/ }).click();

    await page.getByRole("button", { name: "Adjuntar" }).click();
    await page.getByRole("menuitem", { name: "Nota de voz: horarios del sábado" }).click();
    await expect(page.getByText("Transcripción: ¿A qué hora abren los sábados?")).toBeVisible({
      timeout: 10_000,
    });
    await expect(page.locator('[data-sender="agent"]').first()).toBeVisible();

    await page.getByRole("button", { name: "Adjuntar" }).click();
    await page.getByRole("menuitem", { name: "Ubicación cerca de Urdesa" }).click();
    await expect(page.getByText(/Urdesa/).first()).toBeVisible({ timeout: 10_000 });

    await page.getByRole("button", { name: "Reiniciar conversación" }).click();
    await expect(page.locator('[data-sender="patient"]')).toHaveCount(0);
    await expect(page.getByText("Aún no hay conversación.").first()).toBeVisible();
  });

  test("shows the typing indicator while a message is in flight", async ({ page }) => {
    await page.route("**/api/v1/channels/simulator/messages", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 500));
      await route.continue();
    });
    const composer = page.getByLabel("Escriba como paciente…");
    await composer.fill("Hola, ¿cuánto cuesta una limpieza?");
    await composer.press("Enter");
    await expect(page.getByTestId("typing-indicator")).toBeVisible();
    await expect(page.getByTestId("typing-indicator")).toBeHidden({ timeout: 15_000 });
    await expect(page.locator('[data-sender="agent"]').first()).toBeVisible();
  });

  test("simulator passes axe and horizontal layout checks", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await expectNoSeriousA11yViolations(page);
    expect(
      await page.evaluate(
        () => document.scrollingElement!.scrollWidth <= document.scrollingElement!.clientWidth,
      ),
    ).toBe(true);
    await page.screenshot({ path: "test-results/t17-simulador-light.png", fullPage: true });
  });
});
