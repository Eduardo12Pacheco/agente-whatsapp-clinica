import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeWaClient } from "../src/fake-client.js";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("fake WhatsApp client", () => {
  it("emits qr, authenticated and ready on the documented schedule", async () => {
    const client = new FakeWaClient();
    /** @type {string[]} */
    const events = [];
    client.on("qr", (value) => events.push(`qr:${typeof value}`));
    client.on("authenticated", () => events.push("authenticated"));
    client.on("ready", () => events.push("ready"));
    await client.initialize();
    expect(events).toEqual(["qr:string"]);
    await vi.advanceTimersByTimeAsync(1_499);
    expect(events).toEqual(["qr:string"]);
    await vi.advanceTimersByTimeAsync(1);
    expect(events).toContain("authenticated");
    await vi.advanceTimersByTimeAsync(1_500);
    expect(events).toContain("ready");
    expect(client.getState()).toBe("ready");
  });

  it("records sends and typing calls without echoing", async () => {
    const client = new FakeWaClient();
    /** @type {any[]} */
    const inbound = [];
    client.on("message", (message) => inbound.push(message));
    await client.initialize();
    await vi.advanceTimersByTimeAsync(3_000);
    await client.sendTyping("593990001001@c.us");
    const sent = await client.sendMessage("593990001001@c.us", "hola");
    await client.clearTyping("593990001001@c.us");
    expect(sent.id._serialized).toContain("593990001001@c.us");
    expect(client.sent).toEqual([{ chatId: "593990001001@c.us", text: "hola" }]);
    expect(client.calls).toEqual([
      "typing:593990001001@c.us",
      "clear:593990001001@c.us",
    ]);
    expect(inbound).toEqual([]);
  });
});
