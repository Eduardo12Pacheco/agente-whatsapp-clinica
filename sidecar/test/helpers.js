/**
 * Shared test helpers: independent HMAC signing (so the server tests do not
 * trust the implementation under test), contract fixture loading and a tiny
 * HTTP server bootstrap.
 */
import { createHmac, createHash } from "node:crypto";
import { readFile } from "node:fs/promises";

const CONTRACT_ROOT = new URL("../../contracts/webjs/", import.meta.url);

/**
 * @param {string} method
 * @param {string} path
 * @param {string|Buffer} body
 * @param {number|string} timestamp
 * @returns {string}
 */
export function canonicalString(method, path, body, timestamp) {
  const digest = createHash("sha256").update(body).digest("hex");
  return `v1\n${timestamp}\n${method.toUpperCase()}\n${path}\n${digest}`;
}

/**
 * @param {string} secret
 * @param {string} method
 * @param {string} path
 * @param {string|Buffer} body
 * @param {number|string} timestamp
 * @returns {string}
 */
export function expectedSignature(secret, method, path, body, timestamp) {
  return createHmac("sha256", secret)
    .update(canonicalString(method, path, body, timestamp))
    .digest("hex");
}

/**
 * @param {string} secret
 * @param {string} method
 * @param {string} path
 * @param {string} body
 * @param {number} timestamp
 * @returns {Record<string, string>}
 */
export function signedHeaders(secret, method, path, body = "", timestamp = 1_700_000_000) {
  const signature = expectedSignature(secret, method, path, body, timestamp);
  return {
    "content-type": "application/json",
    "x-clinic-timestamp": String(timestamp),
    "x-clinic-signature": `v1=${signature}`,
  };
}

/**
 * @param {string} name
 * @returns {Promise<any>}
 */
export async function readContract(name) {
  const text = await readFile(new URL(name, CONTRACT_ROOT), "utf8");
  return JSON.parse(text);
}

/**
 * @param {import("node:http").Server} server
 * @returns {Promise<{baseUrl: string, close: () => Promise<void>}>}
 */
export async function listen(server) {
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(undefined));
  });
  const address = server.address();
  if (address === null || typeof address === "string") {
    throw new Error("server did not bind to a TCP port");
  }
  return {
    baseUrl: `http://127.0.0.1:${address.port}`,
    close: () =>
      new Promise((resolve, reject) => {
        server.close((error) => (error ? reject(error) : resolve(undefined)));
      }),
  };
}
