/**
 * Outbound pacing (D21/S42): a global token bucket of one message per 1.2 s
 * with a burst of three, a per-chat cap of 15 messages per minute, and a
 * humanised typing delay.
 */

const DEFAULT_CAPACITY = 3;
const DEFAULT_REFILL_MS = 1_200;
const DEFAULT_CHAT_LIMIT = 15;
const DEFAULT_WINDOW_MS = 60_000;

/**
 * @param {number} textLength
 * @param {() => number} [rng]
 * @returns {number} milliseconds
 */
export function humanDelay(textLength, rng = Math.random) {
  const base = Math.min(6_000, Math.max(800, 300 + 35 * textLength));
  return Math.min(6_000, Math.round(base * (0.8 + rng() * 0.4)));
}

export class TokenBucket {
  /**
   * @param {{capacity?: number, refillMs?: number, now?: () => number}} [options]
   */
  constructor(options = {}) {
    this.capacity = options.capacity ?? DEFAULT_CAPACITY;
    this.refillMs = options.refillMs ?? DEFAULT_REFILL_MS;
    this._now = options.now ?? Date.now;
    this.tokens = this.capacity;
    this.updatedAt = this._now();
  }

  /**
   * @param {number} [at]
   * @returns {boolean}
   */
  take(at = this._now()) {
    this._refill(at);
    if (this.tokens < 1) {
      return false;
    }
    this.tokens -= 1;
    return true;
  }

  /**
   * @param {number} [at]
   * @returns {number}
   */
  retryAfterMs(at = this._now()) {
    this._refill(at);
    if (this.tokens >= 1) {
      return 0;
    }
    return Math.max(0, this.refillMs - Math.max(0, at - this.updatedAt));
  }

  /** @param {number} at */
  _refill(at) {
    if (this.tokens >= this.capacity) {
      this.updatedAt = at;
      return;
    }
    const elapsed = at - this.updatedAt;
    if (elapsed < this.refillMs) {
      return;
    }
    const added = Math.floor(elapsed / this.refillMs);
    this.tokens = Math.min(this.capacity, this.tokens + added);
    this.updatedAt += added * this.refillMs;
    if (this.tokens >= this.capacity) {
      this.updatedAt = at;
    }
  }
}

export class ChatWindowLimiter {
  /**
   * @param {{limit?: number, windowMs?: number}} [options]
   */
  constructor(options = {}) {
    this.limit = options.limit ?? DEFAULT_CHAT_LIMIT;
    this.windowMs = options.windowMs ?? DEFAULT_WINDOW_MS;
    /** @type {Map<string, number[]>} */
    this.windows = new Map();
  }

  /**
   * @param {string} chatId
   * @param {number} at milliseconds
   * @returns {{allowed: boolean, retryAfterMs: number}}
   */
  check(chatId, at) {
    const current = (this.windows.get(chatId) ?? []).filter(
      (timestamp) => at - timestamp < this.windowMs,
    );
    if (current.length >= this.limit) {
      const oldest = current[0];
      const retryAfterMs = Math.max(1, oldest + this.windowMs - at);
      this.windows.set(chatId, current);
      return { allowed: false, retryAfterMs };
    }
    current.push(at);
    this.windows.set(chatId, current);
    return { allowed: true, retryAfterMs: 0 };
  }
}

export class SendRateLimiter {
  /**
   * @param {{bucket?: TokenBucket, window?: ChatWindowLimiter, now?: () => number}} [options]
   */
  constructor(options = {}) {
    this._now = options.now ?? Date.now;
    this.bucket = options.bucket ?? new TokenBucket({ now: this._now });
    this.window =
      options.window ??
      new ChatWindowLimiter({
        limit: DEFAULT_CHAT_LIMIT,
        windowMs: DEFAULT_WINDOW_MS,
      });
  }

  /**
   * @param {string} chatId
   * @returns {{allowed: boolean, retryAfterMs: number}}
   */
  checkChat(chatId) {
    return this.window.check(chatId, this._now());
  }

  /**
   * Wait for a global send token.
   *
   * @param {string} _chatId
   * @param {(ms: number) => Promise<void>} sleep
   * @returns {Promise<void>}
   */
  async acquire(_chatId, sleep) {
    while (!this.bucket.take(this._now())) {
      await sleep(this.bucket.retryAfterMs(this._now()));
    }
  }
}

export default SendRateLimiter;
