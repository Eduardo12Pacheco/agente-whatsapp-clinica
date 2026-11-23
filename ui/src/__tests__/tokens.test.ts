import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

type Palette = Record<string, string>;

function tokensPath(): string {
  return join(process.cwd(), "src", "styles", "tokens.css");
}

function extractBlock(css: string, selector: string): Palette {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\n\\}`).exec(css);
  if (!match) throw new Error(`block ${selector} not found`);
  const palette: Palette = {};
  for (const line of (match[1] ?? "").split("\n")) {
    const declaration = /^\s*(--[a-z0-9-]+)\s*:\s*(.+?);\s*$/.exec(line);
    if (declaration?.[1] && declaration[2]) palette[declaration[1]] = declaration[2].trim();
  }
  return palette;
}

function parseHex(value: string): [number, number, number] {
  const hex = value.trim();
  if (!/^#([0-9a-f]{6})$/i.test(hex)) throw new Error(`not a hex colour: ${value}`);
  const parsed = Number.parseInt(hex.slice(1), 16);
  return [(parsed >> 16) & 255, (parsed >> 8) & 255, parsed & 255];
}

function resolveColor(value: string, palette: Palette, depth = 0): [number, number, number] {
  if (depth > 10) throw new Error("cyclic token reference");
  const text = value.trim();
  if (text.startsWith("#")) return parseHex(text);
  if (/^--[a-z0-9-]+$/i.test(text)) {
    const resolved = palette[text];
    if (!resolved) throw new Error(`unknown token ${text}`);
    return resolveColor(resolved, palette, depth + 1);
  }
  const variable = /^var\((--[a-z0-9-]+)\)$/i.exec(text);
  if (variable?.[1]) {
    const resolved = palette[variable[1]];
    if (!resolved) throw new Error(`unknown token ${variable[1]}`);
    return resolveColor(resolved, palette, depth + 1);
  }
  const mix = /^color-mix\(in srgb,\s*(.+?)\s+(\d+)%,\s*(.+?)\)$/i.exec(text);
  if (mix?.[1] && mix[2] && mix[3]) {
    const weight = Number(mix[2]) / 100;
    const first = resolveColor(mix[1], palette, depth + 1);
    const second = resolveColor(mix[3], palette, depth + 1);
    return [
      Math.round(first[0] * weight + second[0] * (1 - weight)),
      Math.round(first[1] * weight + second[1] * (1 - weight)),
      Math.round(first[2] * weight + second[2] * (1 - weight)),
    ];
  }
  throw new Error(`cannot resolve colour: ${value}`);
}

function luminance([red, green, blue]: [number, number, number]): number {
  const channel = (value: number) => {
    const normalized = value / 255;
    return normalized <= 0.03928 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue);
}

function contrast(first: string, second: string, palette: Palette): number {
  const a = luminance(resolveColor(first, palette));
  const b = luminance(resolveColor(second, palette));
  const lighter = Math.max(a, b);
  const darker = Math.min(a, b);
  return (lighter + 0.05) / (darker + 0.05);
}

const TEXT_ON_SURFACES = ["--text", "--text-muted", "--text-subtle"] as const;

const SURFACES = ["--bg", "--surface", "--surface-2"] as const;

const STATUS_VARS = ["--success", "--warning", "--danger", "--info"] as const;

function themePalette(css: string, theme: "light" | "dark"): Palette {
  const light = extractBlock(css, ":root");
  if (theme === "light") return light;
  return { ...light, ...extractBlock(css, '[data-theme="dark"]') };
}

describe("design tokens contrast (WCAG AA)", () => {
  const css = readFileSync(tokensPath(), "utf8");

  for (const theme of ["light", "dark"] as const) {
    describe(theme, () => {
      const palette = themePalette(css, theme);
      const blank = (value: string): string => value;

      for (const text of TEXT_ON_SURFACES) {
        for (const surface of SURFACES) {
          it(`${text} on ${surface}`, () => {
            expect(contrast(blank(text), surface, palette)).toBeGreaterThanOrEqual(4.5);
          });
        }
      }

      for (const surface of [...SURFACES, "--accent-soft"] as const) {
        it(`--accent on ${surface}`, () => {
          expect(contrast("--accent", surface, palette)).toBeGreaterThanOrEqual(4.5);
        });
      }

      it("--accent-fg on --accent", () => {
        expect(contrast("--accent-fg", "--accent", palette)).toBeGreaterThanOrEqual(4.5);
      });

      for (const status of STATUS_VARS) {
        it(`${status}-fg on ${status}-soft`, () => {
          expect(contrast(`${status}-fg`, `${status}-soft`, palette)).toBeGreaterThanOrEqual(4.5);
        });
      }

      it("danger button text on --danger", () => {
        const text = theme === "light" ? "--danger-button-fg" : "--accent-fg";
        expect(contrast(text, "--danger", palette)).toBeGreaterThanOrEqual(4.5);
      });
    });
  }
});
