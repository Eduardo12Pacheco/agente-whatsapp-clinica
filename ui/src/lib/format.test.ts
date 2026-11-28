import { describe, expect, it } from "vitest";

import { formatDuration } from "./format";

describe("formatDuration", () => {
  it("uses the DESIGN §9 duration scale", () => {
    expect(formatDuration(0)).toBe("<1 s");
    expect(formatDuration(999)).toBe("<1 s");
    expect(formatDuration(12_000)).toBe("12 s");
    expect(formatDuration(245_000)).toBe("4 min 05 s");
    expect(formatDuration(8_100_000)).toBe("2 h 15 min");
  });

  it("never renders a negative duration", () => {
    expect(formatDuration(-719_208_178)).toBe("<1 s");
    expect(formatDuration(Number.NaN)).toBe("<1 s");
  });
});
