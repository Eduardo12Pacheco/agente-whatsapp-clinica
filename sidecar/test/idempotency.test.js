import { describe, expect, it } from "vitest";

import { IdempotencyCache } from "../src/idempotency.js";

describe("outbound idempotency cache", () => {
  it("stores and returns a message id", () => {
    const cache = new IdempotencyCache({ now: () => 1_000 });
    cache.set("key-1", "wamid-1");
    expect(cache.get("key-1")).toBe("wamid-1");
    expect(cache.get("missing")).toBeUndefined();
  });

  it("expires keys after twenty-four hours", () => {
    let now = 1_000;
    const cache = new IdempotencyCache({ now: () => now });
    cache.set("key-1", "wamid-1");
    now += 86_399_999;
    expect(cache.get("key-1")).toBe("wamid-1");
    now += 1;
    expect(cache.get("key-1")).toBeUndefined();
  });

  it("evicts the least recently used key above the capacity", () => {
    const cache = new IdempotencyCache({ max: 2, now: () => 1_000 });
    cache.set("a", "1");
    cache.set("b", "2");
    cache.get("a");
    cache.set("c", "3");
    expect(cache.get("b")).toBeUndefined();
    expect(cache.get("a")).toBe("1");
    expect(cache.get("c")).toBe("3");
  });

  it("executes a factory once per key", async () => {
    const cache = new IdempotencyCache({ now: () => 1_000 });
    let calls = 0;
    const first = await cache.run("key-1", async () => {
      calls += 1;
      return "wamid-1";
    });
    const second = await cache.run("key-1", async () => {
      calls += 1;
      return "wamid-2";
    });
    expect(first).toEqual({ value: "wamid-1", duplicate: false });
    expect(second).toEqual({ value: "wamid-1", duplicate: true });
    expect(calls).toBe(1);
  });
});
