import { expect, test as base } from "@playwright/test";

import { isIgnoredConsoleError } from "./console-rules";

/** Auto-used fixture that fails any test with an unexpected console/page error. */
export const test = base.extend<{ consoleGuard: void }>({
  consoleGuard: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on("console", (message) => {
        if (
          message.type() === "error" &&
          !isIgnoredConsoleError(message.text(), message.location().url)
        ) {
          errors.push(message.text());
        }
      });
      page.on("pageerror", (error) => {
        errors.push(error.message);
      });
      await use();
      expect(errors, `unexpected console errors:\n${errors.join("\n")}`).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
