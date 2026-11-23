import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";

import { describe, expect, it } from "vitest";

const SRC_ROOT = join(process.cwd(), "src");
const HEX = /#[0-9a-fA-F]{3,8}\b/g;
const ALLOWED = new Set(["styles/tokens.css"]);
const TESTS_ROOT = join(SRC_ROOT, "__tests__");

export type HexViolation = { file: string; line: number; match: string };

/** Find raw hexadecimal colours in one source string (tokens.css is exempt). */
export function scanForHex(source: string, file: string): HexViolation[] {
  const violations: HexViolation[] = [];
  const lines = source.split("\n");
  lines.forEach((line, index) => {
    for (const match of line.matchAll(HEX)) {
      violations.push({ file, line: index + 1, match: match[0] });
    }
  });
  return violations;
}

function walk(directory: string, files: string[] = []): string[] {
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry);
    if (statSync(path).isDirectory()) {
      if (path === TESTS_ROOT) continue;
      walk(path, files);
    } else if (/\.(ts|tsx|css)$/.test(entry)) {
      files.push(path);
    }
  }
  return files;
}

describe("no raw hex colours", () => {
  it("uses tokens for every colour outside tokens.css", () => {
    const failures = walk(SRC_ROOT)
      .filter((file) => !ALLOWED.has(relative(SRC_ROOT, file).split(sep).join("/")))
      .flatMap((file) => scanForHex(readFileSync(file, "utf8"), file));
    expect(failures).toEqual([]);
  });

  it("fails when a hex colour is added (self-test)", () => {
    const violations = scanForHex("const colour = '#123456';", "fixture.ts");
    expect(violations).toHaveLength(1);
    expect(violations[0]?.match).toBe("#123456");
  });

  it("allows CSS variable references", () => {
    expect(scanForHex("const colour = 'var(--accent)';", "fixture.ts")).toEqual([]);
  });
});
