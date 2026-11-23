/**
 * Structured logger (pino) for the sidecar. Message bodies and secrets are
 * never logged; event names and ids are.
 */
import pino from "pino";

/**
 * @param {string} [level]
 * @returns {import("pino").Logger}
 */
export function createLogger(level = "info") {
  return pino({
    level,
    base: { service: "clinic-wa-sidecar" },
    redact: {
      paths: ["secret", "*.secret", "headers.x-clinic-signature", "headers.authorization"],
      censor: "[redacted]",
    },
  });
}
