import { describe, expect, it } from "vitest";

import {
  ChatWindowLimiter,
  SendRateLimiter,
  TokenBucket,
  humanDelay,
} from "../src/rate-limit.js";

describe("rate limiting and humanised delay", () => {
  it("clamps typing delays between 0.8 and 6 seconds", () => {
    expect(humanDelay(1, () => 0.5)).toBe(800);
    expect(humanDelay(1, () => 0)).toBe(640);
    expect(humanDelay(10_000, () => 0.5)).toBe(6_000);
    expect(humanDelay(10_000, () => 1)).toBe(6_000);
  });

  it("scales the typing delay with the text length", () => {
    expect(humanDelay(40, () => 0.5)).toBe(1_700);
    expect(humanDelay(40, () => 0)).toBe(1_360);
    expect(humanDelay(40, () => 1)).toBe(2_040);
  });

  it("allows a burst of three sends then one token every 1.2 seconds", () => {
    let now = 0;
    const bucket = new TokenBucket({ capacity: 3, refillMs: 1_200, now: () => now });
    expect(bucket.take()).toBe(true);
    expect(bucket.take()).toBe(true);
    expect(bucket.take()).toBe(true);
    expect(bucket.take()).toBe(false);
    expect(bucket.retryAfterMs()).toBe(1_200);
    now += 1_200;
    expect(bucket.take()).toBe(true);
    expect(bucket.take()).toBe(false);
  });

  it("caps one chat at fifteen messages per minute", () => {
    let now = 0;
    const limiter = new ChatWindowLimiter({ limit: 15, windowMs: 60_000 });
    for (let index = 0; index < 15; index += 1) {
      expect(limiter.check("chat-a", now).allowed).toBe(true);
      now += 100;
    }
    const denied = limiter.check("chat-a", now);
    expect(denied.allowed).toBe(false);
    expect(denied.retryAfterMs).toBeGreaterThan(0);
    expect(limiter.check("chat-b", now).allowed).toBe(true);
    now += 60_000;
    expect(limiter.check("chat-a", now).allowed).toBe(true);
  });

  it("waits for a token before sending", async () => {
    let now = 0;
    /** @type {number[]} */
    const sleeps = [];
    const limiter = new SendRateLimiter({
      bucket: new TokenBucket({ capacity: 3, refillMs: 1_200, now: () => now }),
      now: () => now,
    });
    for (let index = 0; index < 5; index += 1) {
      await limiter.acquire("chat-a", async (ms) => {
        sleeps.push(ms);
        now += ms;
      });
    }
    expect(sleeps).toEqual([1_200, 1_200]);
    expect(now).toBe(2_400);
  });
});
