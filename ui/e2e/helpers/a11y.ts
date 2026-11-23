import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/**
 * Fail on any serious/critical axe violation in light and dark (DESIGN §2).
 * The token contrast unit test covers colour pairs; axe covers the rendered DOM.
 */
export async function expectNoSeriousA11yViolations(page: Page): Promise<void> {
  for (const theme of ["light", "dark"] as const) {
    await page.evaluate(
      (value) => document.documentElement.setAttribute("data-theme", value),
      theme,
    );
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    const serious = results.violations.filter(
      (violation) => violation.impact === "serious" || violation.impact === "critical",
    );
    expect(
      serious.map(
        (violation) =>
          `${violation.id}: ${violation.help} (${violation.nodes
            .map(
              (node) =>
                `${node.target.join(" ")} :: ${node.failureSummary ?? ""}`,
            )
            .join("; ")})`,
      ),
      `axe violations in ${theme}`,
    ).toEqual([]);
  }
}
