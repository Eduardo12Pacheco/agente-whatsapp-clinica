import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { AUTH_STATE } from "./helpers/auth";
import { test, expect } from "./helpers/console";
import { expectScreenLayout } from "./helpers/layout";

test.describe("patients", () => {
  test.use({ storageState: AUTH_STATE.recepcion });

  test("search finds P0001 and the drawer shows appointments and consent", async ({ page }) => {
    await page.goto("/pacientes");
    await expect(page.getByRole("heading", { name: "Pacientes" })).toBeVisible();

    const search = page.getByLabel("Buscar pacientes");
    await search.fill("Ortiz");
    const row = page.getByRole("row", { name: /María Fernanda Ortiz Vera/ });
    await expect(row).toBeVisible();
    await expect(row).toContainText(/28\d{8}/);
    await expectScreenLayout(page, { table: true });
    await expectNoSeriousA11yViolations(page);

    await row.click();
    await expect(page).toHaveURL(/\/pacientes\/P0001$/);
    await expect(page.getByText("Paciente P0001")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Contacto" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Citas" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Consentimiento" })).toBeVisible();
    await expect(page.getByText(/Otorgado el/)).toBeVisible();
    await expect(page.getByText("Registro clínico")).toHaveCount(0);
    await page.screenshot({ path: "test-results/t18-pacientes-light.png", fullPage: true });
  });

  test("clinician sees the clinical card with the lock banner", async ({ browser }) => {
    const context = await browser.newContext({ storageState: AUTH_STATE.clinician });
    const page = await context.newPage();
    await page.goto("/pacientes/P0001");
    await expect(page.getByText("Registro clínico")).toBeVisible();
    await expect(
      page.getByText("Visible solo para clinician. Nunca se envía por canales."),
    ).toBeVisible();
    await expect(page.getByText("Alergia a la penicilina")).toBeVisible();
    await context.close();
  });

  test("admin gets the erase action and must type the patient id", async ({ browser }) => {
    const context = await browser.newContext({ storageState: AUTH_STATE.admin });
    const page = await context.newPage();
    await page.goto("/pacientes/P0001");
    await page.getByRole("button", { name: "Más acciones" }).click();
    await page.getByText("Anonimizar paciente (LOPDP)").click();
    await expect(page.getByText("Anonimizar paciente", { exact: true })).toBeVisible();
    const confirm = page.getByRole("button", { name: "Anonimizar" });
    await expect(confirm).toBeDisabled();
    await page.getByLabel("Escriba el identificador del paciente").fill("P0001");
    await expect(confirm).toBeEnabled();
    await page.getByRole("button", { name: "Cancelar" }).click();
    await context.close();
  });
});
