import { describe, expect, it } from "vitest";

import { DedupeCache } from "../src/dedupe.js";

describe("inbound dedupe cache", () => {
  it("reports the first event as new and the second as duplicate", () => {
    const cache = new DedupeCache({ now: () => 1_000 });
    expect(cache.seen("evt-1")).toBe(false);
    expect(cache.seen("evt-1")).toBe(true);
    expect(cache.seen("evt-2")).toBe(false);
  });

  it("expires ids after the one-hour TTL", () => {
    let now = 1_000;
    const cache = new DedupeCache({ now: () => now });
    expect(cache.seen("evt-1")).toBe(false);
    now += 3_599_999;
    expect(cache.seen("evt-1")).toBe(true);
    now += 1;
    expect(cache.seen("evt-1")).toBe(false);
  });

  it("evicts the least recently used id above the capacity", () => {
    const cache = new DedupeCache({ max: 2, now: () => 1_000 });
    cache.seen("a");
    cache.seen("b");
    cache.seen("a");
    cache.seen("c");
    expect(cache.has("b")).toBe(false);
    expect(cache.has("a")).toBe(true);
    expect(cache.has("c")).toBe(true);
    expect(cache.size).toBe(2);
  });
});
