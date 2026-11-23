/**
 * Signed forwarding to the Python application (D21): inbound contract events
 * and connection status changes, retried on `1,2,4,8,16,32 s` and then
 * dropped with a log (Python's persistent dedupe makes redelivery safe).
 */
import { signHeaders } from "./signing.js";

const RETRY_DELAYS_MS = [1_000, 2_000, 4_000, 8_000, 16_000, 32_000];

export class RetryForwarder {
  /**
   * @param {{baseUrl: string, secret: string, clock: () => number, logger: any, sleep?: (ms: number) => Promise<void>, fetchImpl?: typeof fetch}} options
   */
  constructor(options) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.secret = options.secret;
    this.clock = options.clock;
    this.logger = options.logger;
    this.sleep =
      options.sleep ??
      ((ms) =>
        new Promise((resolve) => {
          setTimeout(resolve, ms);
        }));
    this.fetchImpl = options.fetchImpl ?? fetch;
  }

  /**
   * @param {string} pathWithQuery
   * @param {Record<string, unknown>} payload
   * @param {string} idempotencyKey
   * @returns {Promise<boolean>}
   */
  async forward(pathWithQuery, payload, idempotencyKey) {
    const body = JSON.stringify(payload);
    const attempts = RETRY_DELAYS_MS.length + 1;
    for (let attempt = 0; attempt < attempts; attempt += 1) {
      if (attempt > 0) {
        await this.sleep(RETRY_DELAYS_MS[attempt - 1]);
      }
      try {
        const headers = {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
          ...signHeaders(this.secret, "POST", pathWithQuery, body, this.clock()),
        };
        const response = await this.fetchImpl(`${this.baseUrl}${pathWithQuery}`, {
          method: "POST",
          headers,
          body,
        });
        if (response.ok) {
          return true;
        }
        this.logger.debug?.(
          { path: pathWithQuery, status: response.status, attempt },
          "forward_attempt_failed",
        );
      } catch (error) {
        this.logger.debug?.(
          { path: pathWithQuery, attempt, error: String(error) },
          "forward_attempt_failed",
        );
      }
    }
    this.logger.warn(
      { path: pathWithQuery, idempotency_key: idempotencyKey, attempts },
      "forward_dropped",
    );
    return false;
  }
}

export { RETRY_DELAYS_MS };
export default RetryForwarder;
