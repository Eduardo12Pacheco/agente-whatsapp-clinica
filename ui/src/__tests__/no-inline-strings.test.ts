import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";

import ts from "typescript";
import { describe, expect, it } from "vitest";

const SRC_ROOT = join(process.cwd(), "src");
const I18N_ROOT = join(SRC_ROOT, "i18n");
const TEXT_LITERAL_ATTRIBUTES = new Set([
  "aria-label",
  "title",
  "placeholder",
  "alt",
  "label",
  "aria-description",
]);
const LETTERS = /[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¿¡]/;

export type Violation = { file: string; line: number; text: string };

/** Scan one TSX source string and return inline UI string violations. */
export function scanSource(source: string, file = "fixture.tsx"): Violation[] {
  const sourceFile = ts.createSourceFile(
    file,
    source,
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const violations: Violation[] = [];

  const record = (node: ts.Node, text: string) => {
    const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
    violations.push({ file, line: line + 1, text: text.trim() });
  };

  const visit = (node: ts.Node): void => {
    if (ts.isJsxText(node) && LETTERS.test(node.text)) {
      record(node, node.text);
    }
    if (ts.isJsxAttribute(node) && TEXT_LITERAL_ATTRIBUTES.has(node.name.getText(sourceFile))) {
      const initializer = node.initializer;
      if (initializer && ts.isStringLiteral(initializer) && LETTERS.test(initializer.text)) {
        record(initializer, initializer.text);
      }
      if (initializer && ts.isJsxExpression(initializer) && initializer.expression) {
        const expression = initializer.expression;
        if (ts.isStringLiteral(expression) && LETTERS.test(expression.text)) {
          record(expression, expression.text);
        }
      }
    }
    ts.forEachChild(node, visit);
  };

  visit(sourceFile);
  return violations;
}

function walk(directory: string, files: string[] = []): string[] {
  for (const entry of readdirSync(directory)) {
    const path = join(directory, entry);
    if (statSync(path).isDirectory()) {
      if (path === I18N_ROOT) continue;
      walk(path, files);
    } else if (entry.endsWith(".tsx") && !entry.endsWith(".test.tsx")) {
      if (entry.endsWith(".states.test.tsx")) continue;
      files.push(path);
    }
  }
  return files;
}

describe("no inline UI strings", () => {
  it("finds no inline literals in production TSX", () => {
    const failures = walk(SRC_ROOT).flatMap((file) => scanSource(readFileSync(file, "utf8"), file));
    expect(
      failures.map((item) => `${relative(SRC_ROOT, item.file).split(sep).join("/")}:${item.line}`),
    ).toEqual([]);
  });

  it("fails when a literal is added (self-test)", () => {
    const fixture = `
      export function Bad() {
        return <div aria-label="Cerrar panel">Hola, soy un literal</div>;
      }
    `;
    const violations = scanSource(fixture);
    expect(violations).toHaveLength(2);
    expect(violations[0]?.text).toContain("Cerrar panel");
    expect(violations[1]?.text).toContain("Hola");
  });

  it("accepts translated strings", () => {
    const fixture = `
      import { t } from "@/i18n/es-EC";
      export function Good() {
        return <div aria-label={t("drawer.close")}>{t("app.name")}</div>;
      }
    `;
    expect(scanSource(fixture)).toEqual([]);
  });
});
