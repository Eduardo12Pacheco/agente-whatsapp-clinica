/**
 * Environment parsing for the sidecar (D21). All values come from the process
 * environment so the Compose bundle and `clinic-wa whatsapp link` agree.
 */
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

/**
 * @typedef {Object} SidecarConfig
 * @property {string} host
 * @property {number} port
 * @property {string} pythonBaseUrl
 * @property {string} dataDir
 * @property {string|null} secret
 * @property {string|null} secretFile
 * @property {string|null} puppeteerExecutablePath
 * @property {boolean} noSandbox
 * @property {boolean} fakeWa
 * @property {string} logLevel
 */

/**
 * @param {Record<string, string|undefined>} [env]
 * @returns {SidecarConfig}
 */
export function loadConfig(env = process.env) {
  const port = parseInteger(env.SIDECAR_PORT, 21_010, "SIDECAR_PORT", 1, 65_535);
  const dataDir = resolve(env.SIDECAR_DATA_DIR || join(process.cwd(), "data"));
  return {
    host: env.SIDECAR_HOST || "127.0.0.1",
    port,
    pythonBaseUrl: (env.PYTHON_BASE_URL || "http://127.0.0.1:21000").replace(/\/+$/, ""),
    dataDir,
    secret: env.SIDECAR_SECRET || null,
    secretFile: env.SIDECAR_SECRET_FILE || null,
    puppeteerExecutablePath: env.PUPPETEER_EXECUTABLE_PATH || null,
    noSandbox: parseBoolean(env.SIDECAR_NO_SANDBOX),
    fakeWa: parseBoolean(env.SIDECAR_FAKE_WA),
    logLevel: env.SIDECAR_LOG_LEVEL || "info",
  };
}

/**
 * Resolve the shared HMAC secret from the environment or a mounted key file.
 *
 * @param {{secret: string|null, secretFile: string|null}} config
 * @returns {string}
 */
export function resolveSecret(config) {
  if (config.secret) {
    return config.secret;
  }
  if (config.secretFile) {
    const value = readFileSync(config.secretFile, "utf8").trim();
    if (value) {
      return value;
    }
  }
  throw new Error(
    "no shared secret configured: set SIDECAR_SECRET or SIDECAR_SECRET_FILE",
  );
}

/**
 * @param {string|undefined} raw
 * @param {number} fallback
 * @param {string} name
 * @param {number} min
 * @param {number} max
 * @returns {number}
 */
function parseInteger(raw, fallback, name, min, max) {
  if (raw === undefined || raw === "") {
    return fallback;
  }
  const value = Number(raw);
  if (!Number.isInteger(value) || value < min || value > max) {
    throw new Error(`${name} must be an integer between ${min} and ${max}`);
  }
  return value;
}

/**
 * @param {string|undefined} raw
 * @returns {boolean}
 */
function parseBoolean(raw) {
  return ["1", "true", "yes", "on"].includes(String(raw ?? "").toLowerCase());
}
