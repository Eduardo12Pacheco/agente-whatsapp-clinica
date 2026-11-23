/**
 * Sidecar HTTP API (D21): signed loopback endpoints for status, link/unlink,
 * outbound messages and the fake-mode debug view. Node `http` only, no
 * framework; HMAC verification covers the exact raw body bytes.
 */
import { rm } from "node:fs/promises";
import { createServer as createHttpServer } from "node:http";
import { join } from "node:path";

import QRCode from "qrcode";

import { IdempotencyCache } from "./idempotency.js";
import { humanDelay } from "./rate-limit.js";
import { verifySignature } from "./signing.js";

const MAX_BODY_BYTES = 3 * 1024 * 1024;
const TEXT_CHUNK = 3_500;
const WWEBJS_VERSION = "1.34.8";

/**
 * @typedef {Object} ServerDeps
 * @property {string} secret
 * @property {import("./config.js").SidecarConfig & {fakeMode?: boolean}} config
 * @property {import("./state.js").ConnectionState} state
 * @property {import("./wa-adapter.js").WaClient} client
 * @property {import("./rate-limit.js").SendRateLimiter} rateLimiter
 * @property {() => number} now
 * @property {(ms: number) => Promise<void>} sleep
 * @property {any} logger
 * @property {IdempotencyCache} [idempotency]
 */

/**
 * @param {ServerDeps} deps
 * @returns {import("node:http").Server}
 */
export function createServer(deps) {
  const handler = createRequestHandler({
    ...deps,
    idempotency: deps.idempotency ?? new IdempotencyCache({ now: deps.now }),
  });
  return createHttpServer((request, response) => {
    void handler(request, response).catch((error) => {
      deps.logger.error({ error: String(error) }, "request_failed");
      if (!response.headersSent) {
        sendJson(response, 500, { error: "internal" });
      } else {
        response.end();
      }
    });
  });
}

/**
 * @param {ServerDeps & {idempotency: IdempotencyCache}} deps
 * @returns {(request: import("node:http").IncomingMessage, response: import("node:http").ServerResponse) => Promise<void>}
 */
export function createRequestHandler(deps) {
  return async (request, response) => {
    const method = String(request.method ?? "GET").toUpperCase();
    const pathWithQuery = request.url ?? "/";
    const pathname = pathWithQuery.split("?")[0];

    if (method === "GET" && pathname === "/v1/health") {
      sendJson(response, 200, { ok: true });
      return;
    }

    /** @type {Buffer} */
    let body;
    try {
      body = await readBody(request);
    } catch (error) {
      if (error instanceof BodyTooLarge) {
        sendJson(response, 413, { error: "body_too_large" });
        return;
      }
      sendJson(response, 400, { error: "invalid_body" });
      return;
    }

    const timestamp = header(request, "x-clinic-timestamp");
    const signature = header(request, "x-clinic-signature");
    const nowSeconds = Math.floor(deps.now() / 1_000);
    if (
      timestamp === "" ||
      signature === "" ||
      !verifySignature(
        deps.secret,
        method,
        pathWithQuery,
        body,
        timestamp,
        signature,
        nowSeconds,
      )
    ) {
      sendJson(response, 401, { error: "invalid_signature" });
      return;
    }

    if (method === "GET" && pathname === "/v1/status") {
      sendJson(response, 200, statusPayload(deps));
      return;
    }

    if (method === "POST" && pathname === "/v1/link") {
      await handleLink(deps, response);
      return;
    }

    if (method === "POST" && pathname === "/v1/unlink") {
      await handleUnlink(deps, response);
      return;
    }

    if (method === "POST" && pathname === "/v1/messages") {
      await handleMessage(deps, body, request, response);
      return;
    }

    if (method === "GET" && pathname === "/v1/_debug/sent") {
      if (!deps.config.fakeMode) {
        sendJson(response, 404, { error: "not_found" });
        return;
      }
      const client = /** @type {any} */ (deps.client);
      sendJson(response, 200, { items: client.sent ?? [] });
      return;
    }

    sendJson(response, 404, { error: "not_found" });
  };
}

/**
 * @param {ServerDeps} deps
 * @returns {Record<string, unknown>}
 */
function statusPayload(deps) {
  deps.state.maybeResetReconnectAttempts();
  return {
    ...deps.state.snapshot(),
    wwebjs_version: WWEBJS_VERSION,
    node: process.version,
  };
}

/**
 * @param {ServerDeps} deps
 * @param {import("node:http").ServerResponse} response
 */
async function handleLink(deps, response) {
  if (["starting", "qr", "authenticated", "ready"].includes(deps.state.state)) {
    sendJson(response, 200, statusPayload(deps));
    return;
  }
  deps.state.transition("starting");
  void Promise.resolve(deps.client.initialize()).catch((error) => {
    deps.logger.error({ error: String(error) }, "whatsapp_initialize_failed");
  });
  sendJson(response, 200, statusPayload(deps));
}

/**
 * @param {ServerDeps} deps
 * @param {import("node:http").ServerResponse} response
 */
async function handleUnlink(deps, response) {
  try {
    await deps.client.logout();
  } catch (error) {
    deps.logger.debug?.({ error: String(error) }, "whatsapp_logout_failed");
  }
  try {
    await deps.client.destroy();
  } catch (error) {
    deps.logger.debug?.({ error: String(error) }, "whatsapp_destroy_failed");
  }
  await deleteSessionDir(join(deps.config.dataDir, "session"));
  if (deps.state.state !== "stopped") {
    deps.state.transition("stopped");
  }
  sendJson(response, 200, { state: "stopped" });
}

/**
 * @param {ServerDeps & {idempotency: IdempotencyCache}} deps
 * @param {Buffer} body
 * @param {import("node:http").IncomingMessage} request
 * @param {import("node:http").ServerResponse} response
 */
async function handleMessage(deps, body, request, response) {
  const key = header(request, "idempotency-key");
  if (key === "") {
    sendJson(response, 400, { error: "idempotency_key_required" });
    return;
  }
  const payload = parseJson(body);
  if (
    payload === null ||
    typeof payload.chat_id !== "string" ||
    payload.chat_id === "" ||
    typeof payload.text !== "string"
  ) {
    sendJson(response, 400, { error: "invalid_request" });
    return;
  }

  const existing = deps.idempotency.get(key);
  if (existing !== undefined) {
    sendJson(response, 200, {
      message_id: existing,
      sent_at: Math.floor(deps.now() / 1_000),
      duplicate: true,
    });
    return;
  }
  if (deps.state.state !== "ready") {
    sendJson(response, 409, { error: "not_ready" });
    return;
  }

  const chatLimit = deps.rateLimiter.checkChat(payload.chat_id);
  if (!chatLimit.allowed) {
    sendJson(response, 429, {
      error: "rate_limited",
      retry_after_ms: chatLimit.retryAfterMs,
    });
    return;
  }

  try {
    const result = await deps.idempotency.run(key, async () => {
      await deps.rateLimiter.acquire(payload.chat_id, deps.sleep);
      let messageId = "";
      for (const chunk of splitText(payload.text, TEXT_CHUNK)) {
        await deps.client.sendTyping(payload.chat_id);
        await deps.sleep(humanDelay(chunk.length));
        const sent = await deps.client.sendMessage(payload.chat_id, chunk);
        messageId = String(sent?.id?._serialized ?? "");
        await deps.client.clearTyping(payload.chat_id);
      }
      return messageId;
    });
    sendJson(response, 200, {
      message_id: result.value,
      sent_at: Math.floor(deps.now() / 1_000),
      duplicate: result.duplicate,
    });
  } catch (error) {
    deps.logger.error({ error: String(error) }, "whatsapp_send_failed");
    sendJson(response, 502, { error: "send_failed" });
  }
}

/**
 * Split long text on blank lines into chunks no longer than `limit`
 * (D21). A single over-long paragraph is hard-split as a last resort.
 *
 * @param {string} text
 * @param {number} [limit]
 * @returns {string[]}
 */
export function splitText(text, limit = TEXT_CHUNK) {
  const value = String(text ?? "");
  if (value.length <= limit) {
    return [value];
  }
  /** @type {string[]} */
  const chunks = [];
  let current = "";
  for (const paragraph of value.split(/\n\s*\n/)) {
    if (paragraph.length > limit) {
      if (current !== "") {
        chunks.push(current);
        current = "";
      }
      for (let index = 0; index < paragraph.length; index += limit) {
        chunks.push(paragraph.slice(index, index + limit));
      }
      continue;
    }
    if (current === "") {
      current = paragraph;
    } else if (current.length + 2 + paragraph.length <= limit) {
      current = `${current}\n\n${paragraph}`;
    } else {
      chunks.push(current);
      current = paragraph;
    }
  }
  if (current !== "") {
    chunks.push(current);
  }
  return chunks.filter((chunk) => chunk.length > 0);
}

/**
 * @param {string} qr
 * @returns {Promise<string>}
 */
export function toQrDataUrl(qr) {
  return QRCode.toDataURL(qr, { margin: 2, width: 280 });
}

/**
 * @param {string} directory
 * @returns {Promise<void>}
 */
export async function deleteSessionDir(directory) {
  await rm(directory, { recursive: true, force: true });
}

class BodyTooLarge extends Error {}

/**
 * @param {import("node:http").IncomingMessage} request
 * @returns {Promise<Buffer>}
 */
async function readBody(request) {
  /** @type {Buffer[]} */
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    size += buffer.length;
    if (size > MAX_BODY_BYTES) {
      throw new BodyTooLarge();
    }
    chunks.push(buffer);
  }
  return Buffer.concat(chunks);
}

/**
 * @param {import("node:http").IncomingMessage} request
 * @param {string} name
 * @returns {string}
 */
function header(request, name) {
  const value = request.headers[name];
  if (Array.isArray(value)) {
    return value[0] ?? "";
  }
  return value ?? "";
}

/**
 * @param {Buffer} body
 * @returns {Record<string, any>|null}
 */
function parseJson(body) {
  if (body.length === 0) {
    return null;
  }
  try {
    const parsed = JSON.parse(body.toString("utf8"));
    return parsed !== null && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * @param {import("node:http").ServerResponse} response
 * @param {number} status
 * @param {Record<string, unknown>} payload
 */
function sendJson(response, status, payload) {
  const body = JSON.stringify(payload);
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(body),
  });
  response.end(body);
}

export default createServer;
