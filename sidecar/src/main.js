/**
 * Sidecar entry point: wire the WhatsApp client, the connection state
 * machine, the per-chat queue and the signed HTTP server (D21).
 */
import { randomUUID } from "node:crypto";

import { ReconnectBackoff } from "./backoff.js";
import { loadConfig, resolveSecret } from "./config.js";
import { DedupeCache } from "./dedupe.js";
import { FakeWaClient } from "./fake-client.js";
import { RetryForwarder } from "./forwarder.js";
import { IdempotencyCache } from "./idempotency.js";
import { createLogger } from "./logger.js";
import { normalizeMessage } from "./normalize.js";
import { SerialQueue } from "./queue.js";
import { SendRateLimiter } from "./rate-limit.js";
import { createServer, toQrDataUrl } from "./server.js";
import { ConnectionState } from "./state.js";
import { createWaClient } from "./wa-adapter.js";

const INBOUND_PATH = "/api/v1/channels/webjs/inbound";
const STATUS_PATH = "/api/v1/channels/webjs/status-events";
const RECONNECT_STATES = new Set(["CONFLICT", "UNPAIRED", "UNLAUNCHED", "TIMEOUT"]);

/** @param {number} ms */
const sleep = (ms) =>
  new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

const config = loadConfig();
const logger = createLogger(config.logLevel);
const secret = resolveSecret(config);
const state = new ConnectionState();
const backoff = new ReconnectBackoff();
const queue = new SerialQueue();
const dedupe = new DedupeCache();
const idempotency = new IdempotencyCache();
const rateLimiter = new SendRateLimiter();
const forwarder = new RetryForwarder({
  baseUrl: config.pythonBaseUrl,
  secret,
  logger,
  clock: () => Math.floor(Date.now() / 1_000),
});

/** @typedef {import("./wa-adapter.js").WaClient} WaClient */

/** @returns {WaClient} */
function newClient() {
  return config.fakeWa ? new FakeWaClient({ logger }) : createWaClient(config, logger);
}

/** @type {WaClient} */
let activeClient = newClient();

const client = /** @type {WaClient} */ ({
  on(event, handler) {
    activeClient.on(event, handler);
  },
  initialize() {
    return activeClient.initialize();
  },
  destroy() {
    return activeClient.destroy();
  },
  logout() {
    return activeClient.logout();
  },
  sendMessage(chatId, text) {
    return activeClient.sendMessage(chatId, text);
  },
  sendTyping(chatId) {
    return activeClient.sendTyping(chatId);
  },
  clearTyping(chatId) {
    return activeClient.clearTyping(chatId);
  },
  downloadMedia(message) {
    return activeClient.downloadMedia(message);
  },
  getState() {
    return activeClient.getState();
  },
  getMe() {
    return activeClient.getMe?.() ?? null;
  },
});

/**
 * @param {string} stateName
 * @param {Record<string, unknown>} [extra]
 */
function forwardStatus(stateName, extra = {}) {
  void forwarder.forward(
    STATUS_PATH,
    { state: stateName, ...extra },
    `status-${stateName}-${Date.now()}-${randomUUID()}`,
  );
}

/**
 * @param {WaClient} wa
 */
function wire(wa) {
  wa.on("qr", (qr) => {
    void (async () => {
      try {
        const dataUrl = await toQrDataUrl(String(qr));
        state.setQr(dataUrl);
        forwardStatus("qr", { qr: true });
      } catch (error) {
        logger.error({ error: String(error) }, "qr_render_failed");
      }
    })();
  });
  wa.on("authenticated", () => {
    if (state.state === "starting" || state.state === "qr") {
      state.transition("authenticated");
    }
    forwardStatus("authenticated");
  });
  wa.on("ready", () => {
    state.setReady(wa.getMe?.() ?? null);
    backoff.markReady();
    forwardStatus("ready");
  });
  wa.on("auth_failure", (reason) => {
    scheduleReconnect("auth_failure", String(reason ?? ""));
  });
  wa.on("disconnected", (reason) => {
    scheduleReconnect("disconnected", String(reason ?? ""));
  });
  wa.on("change_state", (next) => {
    const value = String(next ?? "");
    if (RECONNECT_STATES.has(value)) {
      scheduleReconnect(`change_state:${value}`);
    }
  });
  wa.on("message", (message) => {
    const chatKey = String(message?.from ?? "unknown");
    void queue.run(chatKey, async () => {
      const eventId = String(message?.id?._serialized ?? "");
      if (eventId !== "" && dedupe.seen(eventId)) {
        logger.debug({ event_id: eventId }, "inbound_duplicate_ignored");
        return;
      }
      try {
        const payload = await normalizeMessage(message);
        if (payload === null) {
          return;
        }
        await forwarder.forward(
          INBOUND_PATH,
          /** @type {Record<string, unknown>} */ (payload),
          payload.event_id || eventId || randomUUID(),
        );
      } catch (error) {
        logger.warn({ error: String(error), event_id: eventId }, "inbound_normalize_failed");
      }
    });
  });
}

wire(activeClient);

/** @type {NodeJS.Timeout|null} */
let reconnectTimer = null;
let reconnecting = false;

/**
 * @param {string} reason
 * @param {string} [detail]
 */
function scheduleReconnect(reason, detail = "") {
  if (reconnectTimer !== null || reconnecting) {
    return;
  }
  if (state.state !== "disconnected") {
    try {
      state.transition("disconnected");
    } catch {
      // already stopped or otherwise not transitionable; the retry still runs
    }
  }
  state.noteReconnectAttempt();
  const delay = backoff.nextDelay();
  logger.warn({ reason, detail, delay }, "whatsapp_reconnect_scheduled");
  forwardStatus("disconnected", { detail });
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    void reconnect();
  }, delay);
}

async function reconnect() {
  if (state.state === "ready" || reconnecting) {
    return;
  }
  reconnecting = true;
  try {
    try {
      await activeClient.destroy();
    } catch {
      // the old client may already be gone
    }
    activeClient = newClient();
    wire(activeClient);
    if (state.state !== "starting") {
      state.transition("starting");
    }
    await activeClient.initialize();
  } catch (error) {
    logger.error({ error: String(error) }, "whatsapp_reconnect_failed");
    reconnecting = false;
    scheduleReconnect("reconnect_failed");
    return;
  }
  reconnecting = false;
}

const server = createServer({
  secret,
  config: /** @type {any} */ ({ ...config, fakeMode: config.fakeWa }),
  state,
  client,
  rateLimiter,
  idempotency,
  now: Date.now,
  sleep,
  logger,
});

server.listen(config.port, config.host, () => {
  logger.info(
    { host: config.host, port: config.port, fake: config.fakeWa },
    "sidecar_listening",
  );
  state.transition("starting");
  void activeClient.initialize().catch((error) => {
    logger.error({ error: String(error) }, "whatsapp_initialize_failed");
    scheduleReconnect("initialize_failed");
  });
});

let shuttingDown = false;

/**
 * @param {string} signal
 */
async function shutdown(signal) {
  if (shuttingDown) {
    return;
  }
  shuttingDown = true;
  logger.info({ signal }, "sidecar_shutdown");
  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer);
  }
  await new Promise((resolve) => {
    server.close(() => resolve(undefined));
  });
  try {
    await activeClient.destroy();
  } catch {
    // best effort
  }
  process.exit(0);
}

process.on("SIGINT", () => {
  void shutdown("SIGINT");
});
process.on("SIGTERM", () => {
  void shutdown("SIGTERM");
});
