import { apiLogin, postSimulator } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { expectScreenLayout } from "./helpers/layout";
import { startServer, type ServerHandle } from "./helpers/server";

const P0001_PHONE = "+593 99 000 1001";
const ACTION_TEXT =
  "Cancelar cita del 2 dic 10:00 — Limpieza dental (profilaxis) — Dra. Valeria Mendoza";

let server: ServerHandle;

test.describe("approvals", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21036 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test("creates an approval from the simulator, rejects without reason and approves", async ({
    page,
  }) => {
    await apiLogin(page, server);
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

    await page.goto(`${server.baseURL}/aprobaciones`);
    await expect(page.getByRole("heading", { name: "Aprobaciones" })).toBeVisible();
    await expect(page.getByText("Riesgo alto")).toBeVisible();
    await expect(page.getByRole("heading", { name: ACTION_TEXT })).toBeVisible();
    await expect(page.getByText("Regla: Cancelación con menos de 24 h")).toBeVisible();
    await expect(page.getByText("cancel_lt_24h")).toBeVisible();
    await expect(page.getByTestId("approval-countdown-ring")).toBeVisible();
    await expect(page.getByText("María Fernanda Ortiz Vera")).toBeVisible();
    // The requested-at relative time is volatile too; the countdown is last.
    await expect(page.getByTestId("approval-card").locator("[data-volatile]").last()).toHaveText(
      /^\d{2}:\d{2}$/,
    );

    await expectScreenLayout(page);
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t18-aprobaciones-light.png", fullPage: true });

    await page.getByRole("button", { name: "Rechazar" }).click();
    const confirmReject = page.getByRole("button", { name: "Confirmar rechazo" });
    await expect(confirmReject).toBeDisabled();
    await expect(page.getByLabel("Motivo")).toBeVisible();
    await page.getByRole("button", { name: "Cancelar" }).click();

    await page.getByRole("button", { name: "Aprobar" }).click();
    await expect(page.getByRole("heading", { name: ACTION_TEXT })).toHaveCount(0, {
      timeout: 10_000,
    });

    await page.getByRole("button", { name: "Resueltas" }).click();
    await expect(page.getByText("Aprobada")).toBeVisible();
    await expect(page.getByText(ACTION_TEXT)).toBeVisible();

    await page.goto(`${server.baseURL}/simulador`);
    await page.getByLabel("Escribir como").click();
    await page.getByRole("option", { name: /P0001/ }).click();
    await expect(page.getByText(/Su cita fue cancelada/)).toBeVisible({ timeout: 10_000 });
  });
});
