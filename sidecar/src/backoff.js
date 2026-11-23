/**
 * Reconnect backoff (D21): `min(60 s, 1 s * 2^n) * (0.75...1.25)`, with the
 * attempt counter reset after five minutes of `ready`.
 */

const BASE_MS = 1_000;
const MAX_MS = 60_000;
const READY_RESET_MS = 5 * 60 * 1_000;

/**
 * @param {number} attempt zero-based
 * @param {() => number} [rng]
 * @returns {number} delay in milliseconds
 */
export function nextDelay(attempt, rng = Math.random) {
  const safeAttempt = Math.max(0, Math.min(attempt, 16));
  const base = Math.min(MAX_MS, BASE_MS * 2 ** safeAttempt);
  const jitter = 0.75 + rng() * 0.5;
  return Math.min(MAX_MS, Math.round(base * jitter));
}

export class ReconnectBackoff {
  /**
   * @param {{rng?: () => number, now?: () => number}} [options]
   */
  constructor(options = {}) {
    this._rng = options.rng ?? Math.random;
    this._now = options.now ?? Date.now;
    this.attempts = 0;
    /** @type {number|null} */
    this.readyAt = null;
  }

  /**
   * @param {number} [at]
   * @returns {number}
   */
  nextDelay(at = this._now()) {
    if (this.readyAt !== null && at - this.readyAt >= READY_RESET_MS) {
      this.attempts = 0;
    }
    const delay = nextDelay(this.attempts, this._rng);
    this.attempts += 1;
    return delay;
  }

  /**
   * @param {number} [at]
   */
  markReady(at = this._now()) {
    this.readyAt = at;
  }

  reset() {
    this.attempts = 0;
    this.readyAt = null;
  }
}

export default ReconnectBackoff;
