import { describe, expect, it } from "vitest";

import { isIgnoredConsoleError } from "../../e2e/helpers/console-rules";

describe("e2e console guard", () => {
  it("ignores only the Radix scroll-lock CSP message", () => {
    expect(
      isIgnoredConsoleError(
        "Refused to apply inline style because it violates the following Content Security Policy directive: \"style-src 'self'\".",
      ),
    ).toBe(true);
    expect(isIgnoredConsoleError("Uncaught TypeError: boom")).toBe(false);
    expect(
      isIgnoredConsoleError(
        "Failed to load resource: the server responded with a status of 401 (Unauthorized)",
        "http://127.0.0.1:21030/api/v1/auth/login",
      ),
    ).toBe(true);
    expect(
      isIgnoredConsoleError(
        "Failed to load resource: the server responded with a status of 401 (Unauthorized)",
        "http://127.0.0.1:21030/api/v1/approvals",
      ),
    ).toBe(false);
    expect(
      isIgnoredConsoleError(
        "Failed to load resource: the server responded with a status of 500 (Internal Server Error)",
        "http://127.0.0.1:21030/api/v1/auth/me",
      ),
    ).toBe(false);
    expect(
      isIgnoredConsoleError(
        "Refused to load the script because it violates the following Content Security Policy directive: \"script-src 'self'\"",
      ),
    ).toBe(false);
  });
});
