import { describe, expect, it } from "vitest";

import { ReconnectBackoff, nextDelay } from "../src/backoff.js";

describe("reconnect backoff", () => {
  it("follows 1, 2, 4, 8, 16, 32 seconds with a neutral random source", () => {
    const delays = [0, 1, 2, 3, 4, 5].map((attempt) => nextDelay(attempt, () => 0.5));
    expect(delays).toEqual([1_000, 2_000, 4_000, 8_000, 16_000, 32_000]);
  });

  it("caps the delay at 60 seconds", () => {
    expect(nextDelay(10, () => 0.5)).toBe(60_000);
    expect(nextDelay(30, () => 1)).toBe(60_000);
  });

  it("keeps jitter inside +/- 25 percent", () => {
    expect(nextDelay(3, () => 0)).toBe(6_000);
    expect(nextDelay(3, () => 1)).toBe(10_000);
  });

  it("increments its attempt counter per call and resets after five minutes ready", () => {
    const backoff = new ReconnectBackoff({ rng: () => 0.5, now: () => 0 });
    expect(backoff.nextDelay()).toBe(1_000);
    expect(backoff.nextDelay()).toBe(2_000);
    expect(backoff.attempts).toBe(2);
    backoff.markReady(10_000);
    expect(backoff.nextDelay(10_000 + 299_999)).toBe(4_000);
    backoff.reset();
    expect(backoff.attempts).toBe(0);
    backoff.markReady(20_000);
    expect(backoff.nextDelay(20_000 + 300_000)).toBe(1_000);
  });
});
