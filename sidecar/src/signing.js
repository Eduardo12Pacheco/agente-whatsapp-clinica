/**
 * HMAC-SHA256 request signing shared with the Python sidecar client (D21/S41).
 *
 * Canonical string: `v1\n{timestamp}\n{METHOD}\n{path_with_query}\n{sha256_hex(body)}`.
 * The signature is the hex HMAC-SHA256 of that string under the shared secret
 * and travels as `X-Clinic-Signature: v1=<hex>` with `X-Clinic-Timestamp` in
 * unix seconds.
 */
import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export const MAX_SKEW_SECONDS = 300;

/**
 * @param {string|Buffer|Uint8Array} body
 * @returns {string}
 */
export function sha256Hex(body) {
  return createHash("sha256").update(body).digest("hex");
}

/**
 * @param {string} method
 * @param {string} pathWithQuery
 * @param {string|Buffer|Uint8Array} body
 * @param {number|string} timestamp
 * @returns {string}
 */
export function canonicalString(method, pathWithQuery, body, timestamp) {
  return `v1\n${timestamp}\n${method.toUpperCase()}\n${pathWithQuery}\n${sha256Hex(body)}`;
}

/**
 * @param {string} secret
 * @param {string} method
 * @param {string} pathWithQuery
 * @param {string|Buffer|Uint8Array} body
 * @param {number|string} timestamp
 * @returns {string}
 */
export function sign(secret, method, pathWithQuery, body, timestamp) {
  return createHmac("sha256", secret)
    .update(canonicalString(method, pathWithQuery, body, timestamp))
    .digest("hex");
}

/**
 * @param {string} secret
 * @param {string} method
 * @param {string} pathWithQuery
 * @param {string|Buffer|Uint8Array} body
 * @param {number|string} timestamp
 * @returns {Record<string, string>}
 */
export function signHeaders(secret, method, pathWithQuery, body, timestamp) {
  return {
    "X-Clinic-Timestamp": String(timestamp),
    "X-Clinic-Signature": `v1=${sign(secret, method, pathWithQuery, body, timestamp)}`,
  };
}

/**
 * Constant-time verification of an inbound request, including the freshness
 * window. Returns false for malformed timestamps or signatures.
 *
 * @param {string} secret
 * @param {string} method
 * @param {string} pathWithQuery
 * @param {string|Buffer|Uint8Array} body
 * @param {number|string} timestamp
 * @param {string} signature
 * @param {number} now unix seconds
 * @param {number} [maxSkew]
 * @returns {boolean}
 */
export function verifySignature(
  secret,
  method,
  pathWithQuery,
  body,
  timestamp,
  signature,
  now,
  maxSkew = MAX_SKEW_SECONDS,
) {
  const stamp = Number(timestamp);
  if (!Number.isFinite(stamp) || Math.abs(now - stamp) > maxSkew) {
    return false;
  }
  const candidate = String(signature ?? "")
    .trim()
    .replace(/^v1=/i, "");
  const expected = sign(secret, method, pathWithQuery, body, stamp);
  const expectedBuffer = Buffer.from(expected, "utf8");
  const candidateBuffer = Buffer.from(candidate, "utf8");
  if (expectedBuffer.length !== candidateBuffer.length) {
    return false;
  }
  return timingSafeEqual(expectedBuffer, candidateBuffer);
}
