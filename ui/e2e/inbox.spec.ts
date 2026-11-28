import { apiLogin, postSimulator } from "./helpers/api";
import { expectNoSeriousA11yViolations } from "./helpers/a11y";
import { test, expect } from "./helpers/console";
import { startServer, type ServerHandle } from "./helpers/server";

const P0001_PHONE = "+593 99 000 1001";
const P0002_PHONE = "+593 99 000 1002";

let server: ServerHandle;

test.describe("inbox", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeAll(async () => {
    server = await startServer({ port: 21034 });
  });

  test.afterAll(async () => {
    await server.stop();
  });

  test.beforeEach(async ({ page }) => {
    await apiLogin(page, server);
  });

  test("a simulator conversation appears over SSE and supports takeover and return", async ({
    page,
  }) => {
    await page.goto(`${server.baseURL}/bandeja`);
    const first = await postSimulator(page, server, {
      phone: P0001_PHONE,
      name: "María Fernanda Ortiz Vera",
      text: "Hola, quiero consultar mis citas",
      scenario_id: "cancelacion_con_aprobacion",
    });

    const row = page.getByRole("button", { name: /María Fernanda Ortiz Vera/ });
    await expect(row).toBeVisible({ timeout: 5_000 });
    await row.click();
    await expect(page).toHaveURL(new RegExp(`/bandeja/${first.conversation_id}`));

    await expect(page.getByText("Hola, quiero consultar mis citas")).toBeVisible();
    const ribbon = page.getByTestId("decision-ribbon-compact").first();
    await expect(ribbon).toBeVisible();
    await expect(ribbon).toContainText("Guard ✓");
    await expect(ribbon).toContainText("Intención «");
    const toolChip = ribbon.getByRole("link", { name: /1 herramienta/ });
    await expect(toolChip).toHaveAttribute("title", /Consultar mis citas/);
    await expect(toolChip).toHaveAttribute("href", /\/trazas\/run_\w+#paso-\d+$/);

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
    expect(third.approval?.id).toBeTruthy();
    expect(third.approval?.rule).toBe("cancel_lt_24h");
    await expect(
      page.getByText("Esta conversación tiene una solicitud pendiente de recepción."),
    ).toBeVisible({ timeout: 5_000 });
    await expect(page.getByRole("link", { name: "Revisar en Aprobaciones" })).toBeVisible();

    await page.getByRole("button", { name: "Tomar conversación" }).click();
    const composer = page.getByLabel("Responda como recepción…");
    await expect(composer).toBeVisible();
    const operatorText = "Le confirmo que recepción revisa su solicitud.";
    await composer.fill(operatorText);
    await composer.press("Enter");
    await expect(
      page.locator('[data-variant="operator"]').filter({ hasText: operatorText }),
    ).toBeVisible();
    await expect(page.locator('[data-variant="operator"]')).toHaveCount(1);

    const conversationUrl = page.url();
    await page.goto(`${server.baseURL}/simulador`);
    await page.getByLabel("Escribir como").click();
    await page.getByRole("option", { name: /P0001/ }).click();
    await expect(page.getByTestId("phone-frame")).toBeVisible();
    await expect(page.getByText(operatorText)).toBeVisible({ timeout: 5_000 });

    await page.goto(conversationUrl);
    await page.getByRole("button", { name: "Devolver al agente" }).click();
    await expect(
      page.getByText("El agente está atendiendo. Tome la conversación para responder.").first(),
    ).toBeVisible();
  });

  test("search, status pills and j/k navigation filter the list", async ({ page }) => {
    await postSimulator(page, server, {
      phone: P0002_PHONE,
      name: "Carlos Andrés Mejía Loor",
      text: "Hola, quiero agendar una limpieza",
      scenario_id: "agendar_con_verificacion",
    });
    await page.goto(`${server.baseURL}/bandeja`);
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toBeVisible();

    const search = page.getByLabel("Buscar conversaciones");
    await search.fill("Mejía");
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toBeVisible();
    await search.fill("zzzz-sin-resultados");
    await expect(page.getByText("No hay conversaciones que coincidan.")).toBeVisible();
    await search.fill("");
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toBeVisible();

    await page.getByRole("button", { name: /^Bloqueadas/ }).click();
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toHaveCount(0);
    await page.getByRole("button", { name: /^Agente/ }).click();
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toBeVisible();

    await page
      .getByLabel("Buscar conversaciones")
      .evaluate((element) => (element as HTMLElement).blur());
    await page.keyboard.press("j");
    await expect(page).toHaveURL(/\/bandeja\/conv_/);
    await expect(page.getByRole("button", { name: /Carlos Andrés Mejía Loor/ })).toHaveAttribute(
      "data-active",
      "true",
    );
  });

  test("clinician sees the P3 card and recepcion does not", async ({ browser, page }) => {
    const created = await postSimulator(page, server, {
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
    await postSimulator(page, server, {
      phone: P0001_PHONE,
      text: "Quiero cancelar mi cita",
      scenario_id: "cancelacion_con_aprobacion",
    });
    const conversationUrl = `${server.baseURL}/bandeja/${created.conversation_id}`;

    await page.goto(conversationUrl);
    await page.getByRole("tab", { name: "Paciente" }).click();
    await expect(page.getByText("María Fernanda Ortiz Vera").first()).toBeVisible();
    await expect(page.getByText("Registro clínico")).toHaveCount(0);

    const clinicianContext = await browser.newContext();
    const clinicianPage = await clinicianContext.newPage();
    await apiLogin(clinicianPage, server, "clinician");
    await clinicianPage.goto(conversationUrl);
    await clinicianPage.getByRole("tab", { name: "Paciente" }).click();
    await expect(clinicianPage.getByText("Registro clínico")).toBeVisible();
    await expect(
      clinicianPage.getByText("Visible solo para clinician. Nunca se envía por canales."),
    ).toBeVisible();
    await clinicianContext.close();
  });

  test("bandeja, conversation and simulator pass axe and layout checks", async ({ page }) => {
    const created = await postSimulator(page, server, {
      phone: P0002_PHONE,
      name: "Carlos Andrés Mejía Loor",
      text: "Hola, quiero agendar una limpieza",
    });
    await page.setViewportSize({ width: 1280, height: 800 });

    await page.goto(`${server.baseURL}/bandeja`);
    await expectNoSeriousA11yViolations(page);
    expect(
      await page.evaluate(
        () => document.scrollingElement!.scrollWidth <= document.scrollingElement!.clientWidth,
      ),
    ).toBe(true);
    await page.goto(`${server.baseURL}/bandeja/${created.conversation_id}`);
    await expect(page.getByText("Hola, quiero agendar una limpieza").first()).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    await page.screenshot({ path: "test-results/t17-bandeja-light.png", fullPage: true });

    await page.goto(`${server.baseURL}/simulador`);
    await expect(page.getByTestId("phone-frame")).toBeVisible();
    await expectNoSeriousA11yViolations(page);
    expect(
      await page.evaluate(
        () => document.scrollingElement!.scrollWidth <= document.scrollingElement!.clientWidth,
      ),
    ).toBe(true);

    for (const path of ["/bandeja", "/simulador"]) {
      await page.goto(`${server.baseURL}${path}`);
      const buttons = page.locator("button:visible");
      const count = await buttons.count();
      for (let index = 0; index < count; index += 1) {
        const button = buttons.nth(index);
        const text = (await button.innerText()).trim();
        if (!text) {
          await expect(button).toHaveAttribute("aria-label", /.+/);
        }
      }
    }
  });

  test("opens long conversations at the latest message with no bubble under the header", async ({
    page,
  }) => {
    const scrollPhone = "+593 99 000 1003";
    const first = await postSimulator(page, server, {
      phone: scrollPhone,
      name: "Andrea Carolina Vera Loor",
      text: "Mensaje de prueba 1",
    });
    for (let index = 2; index <= 8; index += 1) {
      await postSimulator(page, server, {
        phone: scrollPhone,
        text: `Mensaje de prueba ${index}`,
      });
    }
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(`${server.baseURL}/bandeja/${first.conversation_id}`);
    await expect(page.getByText("Mensaje de prueba 8").first()).toBeVisible();

    const scroll = page.getByTestId("conversation-scroll");
    const metrics = await scroll.evaluate((element) => ({
      top: element.scrollTop,
      height: element.scrollHeight,
      client: element.clientHeight,
    }));
    expect(metrics.height).toBeGreaterThan(metrics.client);
    expect(metrics.top + metrics.client).toBeGreaterThanOrEqual(metrics.height - 2);

    await scroll.evaluate((element) => {
      element.scrollTop = 0;
    });
    const pane = page.locator('section[aria-label="Bandeja"]').nth(1);
    const [header, bubble] = await Promise.all([
      pane.locator("header").first().boundingBox(),
      page.locator('[data-variant="patient"]').first().boundingBox(),
    ]);
    expect(header).not.toBeNull();
    expect(bubble).not.toBeNull();
    expect(bubble!.y).toBeGreaterThanOrEqual(header!.y + header!.height);
  });
});
