/**
 * Outbound idempotency LRU (D21/S42): 2,000 keys with a 24-hour TTL, mapping
 * `Idempotency-Key` to the WhatsApp message id so a retried outbox delivery
 * returns the same id with `duplicate: true`.
 */

const DEFAULT_MAX = 2_000;
const DEFAULT_TTL_MS = 24 * 60 * 60 * 1_000;

/**
 * @template T
 * @typedef {{value: T, at: number}} Entry
 */

export class IdempotencyCache {
  /**
   * @param {{max?: number, ttlMs?: number, now?: () => number}} [options]
   */
  constructor(options = {}) {
    this.max = options.max ?? DEFAULT_MAX;
    this.ttlMs = options.ttlMs ?? DEFAULT_TTL_MS;
    this._now = options.now ?? Date.now;
    /** @type {Map<string, Entry<string>>} */
    this.entries = new Map();
  }

  /**
   * @param {string} key
   * @returns {string|undefined}
   */
  get(key) {
    const at = this._now();
    const entry = this.entries.get(key);
    if (entry === undefined) {
      return undefined;
    }
    if (at - entry.at >= this.ttlMs) {
      this.entries.delete(key);
      return undefined;
    }
    this.entries.delete(key);
    this.entries.set(key, { value: entry.value, at: entry.at });
    return entry.value;
  }

  /**
   * @param {string} key
   * @param {string} value
   */
  set(key, value) {
    this.entries.delete(key);
    this.entries.set(key, { value, at: this._now() });
    while (this.entries.size > this.max) {
      const oldest = this.entries.keys().next().value;
      if (oldest === undefined) {
        return;
      }
      this.entries.delete(oldest);
    }
  }

  /**
   * Execute a factory once per key and remember its result.
   *
   * @param {string} key
   * @param {() => Promise<string>} factory
   * @returns {Promise<{value: string, duplicate: boolean}>}
   */
  async run(key, factory) {
    const existing = this.get(key);
    if (existing !== undefined) {
      return { value: existing, duplicate: true };
    }
    const value = await factory();
    this.set(key, value);
    return { value, duplicate: false };
  }

  get size() {
    return this.entries.size;
  }
}

export default IdempotencyCache;
