import { expect, type Locator, type Page } from "@playwright/test";

/** No horizontal page scroll at 1280×800 (DESIGN §6 rule 7). */
export async function expectNoHorizontalScroll(page: Page): Promise<void> {
  expect(
    await page.evaluate(
      () => document.scrollingElement!.scrollWidth <= document.scrollingElement!.clientWidth,
    ),
  ).toBe(true);
}

/** A pane/page header is exactly 56 px tall (DESIGN §6 rule 4). */
export async function expectPaneHeaderHeight(page: Page): Promise<void> {
  const header = page.locator("main header").first();
  await expect(header).toBeVisible();
  const box = await header.boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(55);
  expect(box?.height ?? 0).toBeLessThanOrEqual(57);
}

/** At most three visible buttons in one action row (DESIGN §6 rule 3). */
export async function expectNoMoreThanThreeButtons(scope: Locator): Promise<void> {
  const buttons = scope.locator("button:visible");
  expect(await buttons.count()).toBeLessThanOrEqual(3);
}

/** Every icon-only button exposes an accessible name (DESIGN §6 rule 8). */
export async function expectIconOnlyButtonsLabeled(page: Page): Promise<void> {
  const buttons = page.locator("button:visible");
  const count = await buttons.count();
  for (let index = 0; index < count; index += 1) {
    const button = buttons.nth(index);
    const text = (await button.innerText()).trim();
    if (!text) await expect(button).toHaveAttribute("aria-label", /.+/);
  }
}

/** Table rows are at least 44 px tall (DESIGN §4). */
export async function expectTableRowHeight(page: Page, min = 44): Promise<void> {
  const heights = await page
    .locator("tbody tr")
    .evaluateAll((rows) => rows.map((row) => row.getBoundingClientRect().height));
  expect(heights.length).toBeGreaterThan(0);
  expect(heights.every((height) => height >= min)).toBe(true);
}

/** Shared layout assertions for the T18 screens. */
export async function expectScreenLayout(
  page: Page,
  options: { table?: boolean } = {},
): Promise<void> {
  await expectNoHorizontalScroll(page);
  await expectPaneHeaderHeight(page);
  await expectNoMoreThanThreeButtons(page.locator("main header").first());
  await expectIconOnlyButtonsLabeled(page);
  if (options.table) await expectTableRowHeight(page);
}
