import { describe, expect, it } from "vitest";

import { ConnectionState } from "../src/state.js";

describe("connection state machine", () => {
  it("starts stopped with a timestamp", () => {
    const state = new ConnectionState({ now: () => 1_000 });
    expect(state.state).toBe("stopped");
    expect(state.since).toBe(1_000);
    expect(state.reconnectAttempts).toBe(0);
  });

  it("walks the planned happy path", () => {
    let now = 1_000;
    const state = new ConnectionState({ now: () => now });
    now = 1_100;
    state.transition("starting");
    now = 1_200;
    state.transition("qr");
    now = 1_300;
    state.transition("authenticated");
    now = 1_400;
    state.transition("ready");
    expect(state.state).toBe("ready");
    expect(state.since).toBe(1_400);
  });

  it("rejects illegal transitions", () => {
    const state = new ConnectionState({ now: () => 1_000 });
    expect(() => state.transition("ready")).toThrow(/illegal transition/i);
    state.transition("starting");
    state.transition("qr");
    expect(() => state.transition("qr")).toThrow(/illegal transition/i);
    state.transition("authenticated");
    state.transition("ready");
    expect(() => state.transition("qr")).toThrow(/illegal transition/i);
  });

  it("allows stopping from every non-stopped state", () => {
    for (const path of [["starting"], ["starting", "qr"], ["starting", "authenticated"]]) {
      const state = new ConnectionState({ now: () => 1_000 });
      for (const next of path) {
        state.transition(next);
      }
      state.transition("stopped");
      expect(state.state).toBe("stopped");
    }
  });

  it("stores the QR data URL and its update time", () => {
    const state = new ConnectionState({ now: () => 1_000 });
    state.transition("starting");
    state.setQr("data:image/png;base64,abc", 2_000);
    expect(state.state).toBe("qr");
    expect(state.qrDataUrl).toBe("data:image/png;base64,abc");
    expect(state.qrUpdatedAt).toBe(2_000);
  });

  it("stores the ready account and exposes the status snapshot", () => {
    const state = new ConnectionState({ now: () => 1_000 });
    state.transition("starting", 1_000);
    state.transition("authenticated", 1_100);
    state.setReady({ phone_last4: "0100" }, 1_200);
    const snapshot = state.snapshot();
    expect(snapshot).toMatchObject({
      state: "ready",
      since: 1_200,
      me: { phone_last4: "0100" },
      reconnect_attempts: 0,
    });
  });

  it("resets reconnect attempts after five minutes ready", () => {
    const state = new ConnectionState({ now: () => 1_000 });
    state.noteReconnectAttempt();
    state.noteReconnectAttempt();
    expect(state.reconnectAttempts).toBe(2);
    state.transition("starting", 1_000);
    state.transition("ready", 2_000);
    state.maybeResetReconnectAttempts(2_000 + 299_999);
    expect(state.reconnectAttempts).toBe(2);
    state.maybeResetReconnectAttempts(2_000 + 300_000);
    expect(state.reconnectAttempts).toBe(0);
  });
});
