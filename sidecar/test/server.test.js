import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { ChatWindowLimiter, SendRateLimiter, TokenBucket } from "../src/rate-limit.js";
import { createServer, deleteSessionDir, splitText, toQrDataUrl } from "../src/server.js";
import { ConnectionState } from "../src/state.js";
import { FakeWaClient } from "./fakes/fake-wa-client.js";
import { listen, signedHeaders } from "./helpers.js";

const SECRET = "test-secret";
const NOW_MS = 1_700_000_000_000;
const NOW_S = Math.floor(NOW_MS / 1_000);

/** @type {import("node:http").Server | null} */
let server = null;
/** @type {(() => Promise<void>) | null} */
let close = null;
/** @type {string} */
let dataDir = "";
/** @type {any} */
let deps = null;

/**
 * @param {Partial<{ready: boolean, rateLimiter: any}>} [options]
 */
function buildDeps(options = {}) {
  const client = new FakeWaClient({ ready: options.ready ?? true });
  const state = new ConnectionState({ now: () => NOW_MS });
  state.transition("starting", NOW_MS);
  if (client.ready) {
    state.transition("ready", NOW_MS);
  }
  const rateLimiter =
    options.rateLimiter ??
    new SendRateLimiter({
      bucket: new TokenBucket({ capacity: 20, refillMs: 1_200, now: () => NOW_MS }),
      window: new ChatWindowLimiter({ limit: 15, now: () => NOW_MS }),
      now: () => NOW_MS,
    });
  return {
    secret: SECRET,
    config: { dataDir, host: "127.0.0.1", port: 0, fakeMode: true },
    state,
    client,
    rateLimiter,
    now: () => NOW_MS,
    sleep: async () => {},
    logger: { info() {}, warn() {}, error() {}, debug() {} },
    qrDataUrl: null,
  };
}

async function start() {
  deps = buildDeps();
  server = createServer(deps);
  const started = await listen(server);
  close = started.close;
  return started.baseUrl;
}

/**
 * @param {string} baseUrl
 * @param {string} path
 * @param {{method?: string, body?: string, timestamp?: number, headers?: Record<string,string>}} [options]
 */
async function signedRequest(baseUrl, path, options = {}) {
  const method = options.method ?? "GET";
  const body = options.body ?? "";
  return fetch(`${baseUrl}${path}`, {
    method,
    body: method === "GET" ? undefined : body,
    headers: {
      ...signedHeaders(SECRET, method, path, body, options.timestamp ?? NOW_S),
      ...options.headers,
    },
  });
}

beforeEach(async () => {
  dataDir = join(
    tmpdir(),
    `clinic-wa-sidecar-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`,
  );
  await mkdir(dataDir, { recursive: true });
});

afterEach(async () => {
  if (close) {
    await close();
  }
  close = null;
  server = null;
  await rm(dataDir, { recursive: true, force: true });
});

describe("sidecar HTTP server", () => {
  it("answers health without a signature", async () => {
    const baseUrl = await start();
    const response = await fetch(`${baseUrl}/v1/health`);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true });
  });

  it("rejects unsigned status requests", async () => {
    const baseUrl = await start();
    const response = await fetch(`${baseUrl}/v1/status`);
    expect(response.status).toBe(401);
  });

  it("rejects expired timestamps", async () => {
    const baseUrl = await start();
    const response = await signedRequest(baseUrl, "/v1/status", { timestamp: NOW_S - 301 });
    expect(response.status).toBe(401);
  });

  it("rejects a body tampered after signing", async () => {
    const baseUrl = await start();
    const signedBody = JSON.stringify({ chat_id: "593990001001@c.us", text: "hola" });
    const response = await fetch(`${baseUrl}/v1/messages`, {
      method: "POST",
      body: JSON.stringify({ chat_id: "593990001001@c.us", text: "adios" }),
      headers: {
        ...signedHeaders(SECRET, "POST", "/v1/messages", signedBody, NOW_S),
        "idempotency-key": "key-1",
      },
    });
    expect(response.status).toBe(401);
    expect(deps.client.sent).toHaveLength(0);
  });

  it("returns the D21 status shape", async () => {
    const baseUrl = await start();
    const response = await signedRequest(baseUrl, "/v1/status");
    expect(response.status).toBe(200);
    const payload = await response.json();
    expect(payload).toMatchObject({
      state: "ready",
      qr_data_url: null,
      qr_updated_at: null,
      me: null,
      reconnect_attempts: 0,
      wwebjs_version: "1.34.8",
    });
    expect(typeof payload.node).toBe("string");
  });

  it("resets reconnect attempts after five minutes ready in the status payload", async () => {
    let now = NOW_MS;
    const state = new ConnectionState({ now: () => now });
    state.transition("starting", now);
    state.transition("ready", now);
    state.noteReconnectAttempt();
    state.noteReconnectAttempt();
    deps = buildDeps();
    deps.state = state;
    deps.now = () => now;
    server = createServer(deps);
    const started = await listen(server);
    close = started.close;
    now += 300_000;
    const response = await signedRequest(started.baseUrl, "/v1/status", {
      timestamp: Math.floor(now / 1_000),
    });
    expect(response.status).toBe(200);
    expect((await response.json()).reconnect_attempts).toBe(0);
  });

  it("returns 409 when the client is not ready", async () => {
    deps = buildDeps({ ready: false });
    server = createServer(deps);
    const started = await listen(server);
    close = started.close;
    const body = JSON.stringify({ chat_id: "593990001001@c.us", text: "hola" });
    const response = await signedRequest(started.baseUrl, "/v1/messages", {
      method: "POST",
      body,
      headers: { "idempotency-key": "key-1" },
    });
    expect(response.status).toBe(409);
    expect(await response.json()).toEqual({ error: "not_ready" });
  });

  it("sends once for a repeated idempotency key", async () => {
    const baseUrl = await start();
    const body = JSON.stringify({ chat_id: "593990001001@c.us", text: "hola" });
    const first = await signedRequest(baseUrl, "/v1/messages", {
      method: "POST",
      body,
      headers: { "idempotency-key": "key-1" },
    });
    const second = await signedRequest(baseUrl, "/v1/messages", {
      method: "POST",
      body,
      headers: { "idempotency-key": "key-1" },
    });
    expect(first.status).toBe(200);
    expect(second.status).toBe(200);
    const firstPayload = await first.json();
    const secondPayload = await second.json();
    expect(firstPayload.duplicate).toBe(false);
    expect(secondPayload.duplicate).toBe(true);
    expect(secondPayload.message_id).toBe(firstPayload.message_id);
    expect(deps.client.sent).toHaveLength(1);
  });

  it("types before sending and clears the typing state afterwards", async () => {
    const baseUrl = await start();
    const body = JSON.stringify({ chat_id: "593990001001@c.us", text: "hola" });
    const response = await signedRequest(baseUrl, "/v1/messages", {
      method: "POST",
      body,
      headers: { "idempotency-key": "key-1" },
    });
    expect(response.status).toBe(200);
    expect(deps.client.calls).toEqual([
      "typing:593990001001@c.us",
      "send:593990001001@c.us",
      "clear:593990001001@c.us",
    ]);
  });

  it("splits 8000 characters on blank lines into chunks under 3500 characters", () => {
    const paragraph = "a".repeat(1_000);
    const text = Array.from({ length: 8 }, () => paragraph).join("\n\n");
    expect(text.length).toBe(8_014);
    const chunks = splitText(text, 3_500);
    expect(chunks.length).toBeGreaterThan(1);
    for (const chunk of chunks) {
      expect(chunk.length).toBeLessThanOrEqual(3_500);
    }
    expect(chunks.join("").replace(/\s/g, "")).toBe(text.replace(/\s/g, ""));
  });

  it("rate-limits the sixteenth message in a minute with retry_after_ms", async () => {
    const limiter = new SendRateLimiter({
      bucket: new TokenBucket({ capacity: 100, refillMs: 1_200, now: () => NOW_MS }),
      window: new ChatWindowLimiter({ limit: 15, now: () => NOW_MS }),
      now: () => NOW_MS,
    });
    deps = buildDeps({ rateLimiter: limiter });
    server = createServer(deps);
    const started = await listen(server);
    close = started.close;
    let last = null;
    for (let index = 0; index < 16; index += 1) {
      const body = JSON.stringify({ chat_id: "593990001001@c.us", text: `hola ${index}` });
      last = await signedRequest(started.baseUrl, "/v1/messages", {
        method: "POST",
        body,
        headers: { "idempotency-key": `key-${index}` },
      });
    }
    expect(last?.status).toBe(429);
    const payload = await last?.json();
    expect(payload.error).toBe("rate_limited");
    expect(payload.retry_after_ms).toBeGreaterThan(0);
  });

  it("unlink logs out, destroys the client and deletes the session dir", async () => {
    const sessionDir = join(dataDir, "session");
    await mkdir(sessionDir, { recursive: true });
    await writeFile(join(sessionDir, "state.json"), "{}");
    const baseUrl = await start();
    const response = await signedRequest(baseUrl, "/v1/unlink", { method: "POST" });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ state: "stopped" });
    expect(deps.client.loggedOut).toBe(1);
    expect(deps.client.destroyed).toBe(1);
    await expect(readFile(join(sessionDir, "state.json"))).rejects.toThrow();
  });

  it("renders a QR string as a PNG data URL", async () => {
    const dataUrl = await toQrDataUrl("FAKE-WA-QR");
    expect(dataUrl.startsWith("data:image/png;base64,")).toBe(true);
  });

  it("deletes a session directory idempotently", async () => {
    const target = join(dataDir, "whatsapp-session");
    await mkdir(target, { recursive: true });
    await deleteSessionDir(target);
    await expect(deleteSessionDir(target)).resolves.toBeUndefined();
  });
});
