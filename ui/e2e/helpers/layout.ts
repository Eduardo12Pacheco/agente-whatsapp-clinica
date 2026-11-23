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

/** Every pane header in the viewport is 56 px tall (DESIGN §6 rule 4). */
export async function expectAllPaneHeaders(page: Page): Promise<void> {
  const headers = page.locator("main header");
  const count = await headers.count();
  expect(count).toBeGreaterThan(0);
  for (let index = 0; index < count; index += 1) {
    const header = headers.nth(index);
    if (!(await header.isVisible())) continue;
    const box = await header.boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(55);
    expect(box?.height ?? 0).toBeLessThanOrEqual(57);
  }
}

/**
 * DESIGN §6 rule 1: at most one primary button per view region
 * (page header, card/pane section or dialog).
 */
export async function expectOnePrimaryPerRegion(page: Page): Promise<void> {
  const violations = await page.evaluate(() => {
    const visible = (element: Element) => {
      const rect = element.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    };
    const counts = new Map<Element, number>();
    for (const button of document.querySelectorAll('button[data-variant="primary"]')) {
      if (!visible(button)) continue;
      const region =
        button.closest('[role="dialog"]') ??
        button.closest("main header") ??
        button.closest("main section") ??
        button.closest("main");
      if (!region) continue;
      counts.set(region, (counts.get(region) ?? 0) + 1);
    }
    return [...counts.entries()]
      .filter(([, count]) => count > 1)
      .map(
        ([region, count]) =>
          `${region.tagName.toLowerCase()} (${count}): ${region.textContent?.slice(0, 120)}`,
      );
  });
  expect(violations).toEqual([]);
}

/** DESIGN §6 rule 3: no row of visible action buttons exceeds three. */
export async function expectAtMostThreeButtonsPerRow(page: Page, max = 3): Promise<void> {
  const violations = await page.evaluate((limit) => {
    const buttons = [...document.querySelectorAll("button")].filter((button) => {
      const rect = button.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return false;
      if (button.closest("nav")) return false;
      // Filters, tabs and segmented controls are navigation, not action rows.
      if (button.hasAttribute("aria-pressed")) return false;
      if (button.closest('[role="tablist"]')) return false;
      return true;
    });
    const rows: { centre: number; labels: string[] }[] = [];
    for (const button of buttons) {
      const rect = button.getBoundingClientRect();
      const centre = rect.top + rect.height / 2;
      const row = rows.find((item) => Math.abs(item.centre - centre) <= 8);
      const label = (button.getAttribute("aria-label") ?? button.textContent ?? "").trim();
      if (row) {
        row.labels.push(label.slice(0, 40));
      } else {
        rows.push({ centre, labels: [label.slice(0, 40)] });
      }
    }
    return rows
      .filter((row) => row.labels.length > limit)
      .map((row) => `${row.labels.length} buttons: ${row.labels.join(" | ")}`);
  }, max);
  expect(violations).toEqual([]);
}

/** DESIGN §6 rule 7: clipped text exposes its full value through a tooltip/title. */
export async function expectTruncatedTextHasTitle(page: Page): Promise<void> {
  const violations = await page.evaluate(() => {
    const offenders: string[] = [];
    for (const element of document.querySelectorAll<HTMLElement>("main *")) {
      const style = getComputedStyle(element);
      const ellipsis = style.textOverflow === "ellipsis";
      const clamped = style.getPropertyValue("-webkit-line-clamp") !== "none";
      if (!ellipsis && !clamped) continue;
      if (element.children.length > 0) continue;
      const rect = element.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      const clipped =
        element.scrollWidth > element.clientWidth + 1 ||
        element.scrollHeight > element.clientHeight + 1;
      if (!clipped) continue;
      const labelled = element.closest("[title]") ?? element.closest("[aria-label]");
      if (!labelled) {
        offenders.push(`${element.tagName.toLowerCase()}: ${element.textContent?.slice(0, 60)}`);
      }
    }
    return offenders;
  });
  expect(violations).toEqual([]);
}

/** DESIGN §6 rule 5: cards and pane headers keep at least 16 px of padding. */
export async function expectMinimumPadding(page: Page): Promise<void> {
  const violations = await page.evaluate(() => {
    const offenders: string[] = [];
    for (const card of document.querySelectorAll("main [data-card]")) {
      const rect = card.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      const style = getComputedStyle(card);
      const padding = Math.min(
        Number.parseFloat(style.paddingTop),
        Number.parseFloat(style.paddingRight),
        Number.parseFloat(style.paddingBottom),
        Number.parseFloat(style.paddingLeft),
      );
      if (padding < 16) {
        offenders.push(`card ${padding}px: ${card.textContent?.slice(0, 40)}`);
      }
    }
    for (const pane of document.querySelectorAll("main [data-pane]")) {
      const header = pane.querySelector(":scope > header");
      if (!header) continue;
      const rect = pane.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) continue;
      const style = getComputedStyle(header);
      const horizontal = Math.min(
        Number.parseFloat(style.paddingLeft),
        Number.parseFloat(style.paddingRight),
      );
      if (horizontal < 16) {
        offenders.push(`pane header ${horizontal}px: ${header.textContent?.slice(0, 40)}`);
      }
    }
    return offenders;
  });
  expect(violations).toEqual([]);
}

/** Full DESIGN §6 sweep used by layout-rules.spec.ts at 1280×800. */
export async function expectDesignRules(page: Page): Promise<void> {
  await expectNoHorizontalScroll(page);
  await expectAllPaneHeaders(page);
  await expectOnePrimaryPerRegion(page);
  await expectAtMostThreeButtonsPerRow(page);
  await expectIconOnlyButtonsLabeled(page);
  await expectTruncatedTextHasTitle(page);
  await expectMinimumPadding(page);
  expect(
    await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight),
  ).toBe(true);
}
