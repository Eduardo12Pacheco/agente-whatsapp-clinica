import { describe, expect, it, vi } from "vitest";

import { RetryForwarder } from "../src/forwarder.js";
import { expectedSignature } from "./helpers.js";

const SECRET = "test-secret";
const NOW_S = 1_700_000_000;

/**
 * @param {Array<number|Error>} script status codes or thrown errors
 */
function harness(script) {
  /** @type {{url: string, init: any}[]} */
  const calls = [];
  /** @type {number[]} */
  const sleeps = [];
  const remaining = [...script];
  const partial = /** @type {any} */ ({});
  const logger = { warn: vi.fn(), info: vi.fn(), error: vi.fn(), debug: vi.fn() };
  const forwarder = new RetryForwarder({
    baseUrl: "http://python.test",
    secret: SECRET,
    clock: () => NOW_S,
    logger,
    sleep: async (/** @type {number} */ ms) => {
      sleeps.push(ms);
    },
    fetchImpl: async (/** @type {string} */ url, /** @type {any} */ init) => {
      calls.push({ url, init });
      const next = remaining.shift() ?? 200;
      if (next instanceof Error) {
        throw next;
      }
      return new Response("{}", { status: next });
    },
  });
  return { forwarder, calls, sleeps, logger, partial };
}

describe("forwarder", () => {
  it("posts one signed request on the happy path", async () => {
    const { forwarder, calls, sleeps } = harness([200]);
    const payload = { event_id: "evt-1", type: "text" };
    await expect(
      forwarder.forward("/api/v1/channels/webjs/inbound", payload, "evt-1"),
    ).resolves.toBe(true);
    expect(sleeps).toEqual([]);
    expect(calls).toHaveLength(1);
    const body = calls[0].init.body;
    expect(calls[0].init.headers["Idempotency-Key"]).toBe("evt-1");
    expect(calls[0].init.headers["X-Clinic-Timestamp"]).toBe(String(NOW_S));
    expect(calls[0].init.headers["X-Clinic-Signature"]).toBe(
      `v1=${expectedSignature(SECRET, "POST", "/api/v1/channels/webjs/inbound", body, NOW_S)}`,
    );
    expect(JSON.parse(body)).toEqual(payload);
  });

  it("retries 1, 2, 4, 8, 16 and 32 seconds then drops with a log", async () => {
    const { forwarder, calls, sleeps, logger } = harness([500, 502, 500, 500, 500, 500, 500]);
    await expect(
      forwarder.forward("/api/v1/channels/webjs/inbound", { event_id: "evt-1" }, "evt-1"),
    ).resolves.toBe(false);
    expect(sleeps).toEqual([1_000, 2_000, 4_000, 8_000, 16_000, 32_000]);
    expect(calls).toHaveLength(7);
    expect(logger.warn).toHaveBeenCalledTimes(1);
  });

  it("stops retrying after a success", async () => {
    const { forwarder, calls, sleeps } = harness([500, new Error("offline"), 200]);
    await expect(
      forwarder.forward("/api/v1/channels/webjs/inbound", { event_id: "evt-1" }, "evt-1"),
    ).resolves.toBe(true);
    expect(calls).toHaveLength(3);
    expect(sleeps).toEqual([1_000, 2_000]);
  });

  it("forwards state changes to the status-events endpoint", async () => {
    const { forwarder, calls } = harness([200]);
    await expect(
      forwarder.forward("/api/v1/channels/webjs/status-events", { state: "ready" }, "status-1"),
    ).resolves.toBe(true);
    expect(calls[0].url).toBe("http://python.test/api/v1/channels/webjs/status-events");
  });
});
