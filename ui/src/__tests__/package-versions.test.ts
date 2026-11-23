import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const PACKAGE = JSON.parse(readFileSync(join(process.cwd(), "package.json"), "utf8")) as {
  version: string;
  packageManager: string;
  dependencies: Record<string, string>;
  devDependencies: Record<string, string>;
};

/** D29 pins the whole UI toolchain; these are the versions acceptance checks. */
const PINNED_DEPENDENCIES: Record<string, string> = {
  react: "19.3.1",
  "react-dom": "19.3.1",
  "react-router": "8.5.2",
  "@tanstack/react-query": "5.108.3",
  "lucide-react": "1.77.0",
  cmdk: "1.1.1",
  recharts: "3.11.0",
};

const PINNED_DEV: Record<string, string> = {
  typescript: "6.0.3",
  vite: "8.3.8",
  "@vitejs/plugin-react": "6.3.0",
  tailwindcss: "4.3.5",
  vitest: "5.1.1",
  "@playwright/test": "1.65.1",
  eslint: "10.15.0",
  "typescript-eslint": "8.73.0",
};

describe("UI toolchain pins", () => {
  it("uses the exact D29 versions", () => {
    for (const [name, version] of Object.entries(PINNED_DEPENDENCIES)) {
      expect(PACKAGE.dependencies[name], name).toBe(version);
    }
    for (const [name, version] of Object.entries(PINNED_DEV)) {
      expect(PACKAGE.devDependencies[name], name).toBe(version);
    }
  });

  it("keeps the development version and pnpm manager", () => {
    expect(PACKAGE.version).toBe("0.1.0-dev.0");
    expect(PACKAGE.packageManager).toBe("pnpm@12.21.0");
  });
});
