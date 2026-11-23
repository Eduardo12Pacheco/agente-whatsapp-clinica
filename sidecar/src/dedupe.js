/**
 * Inbound dedupe LRU (D21/S42): 5,000 ids with a one-hour TTL measured from the
 * first sighting. Access refreshes LRU eviction order but never the TTL.
 */

const DEFAULT_MAX = 5_000;
const DEFAULT_TTL_MS = 60 * 60 * 1_000;

export class DedupeCache {
  /**
   * @param {{max?: number, ttlMs?: number, now?: () => number}} [options]
   */
  constructor(options = {}) {
    this.max = options.max ?? DEFAULT_MAX;
    this.ttlMs = options.ttlMs ?? DEFAULT_TTL_MS;
    this._now = options.now ?? Date.now;
    /** @type {Map<string, number>} first-seen timestamp */
    this.entries = new Map();
  }

  /**
   * @param {string} id
   * @returns {boolean} true when the id was already seen
   */
  seen(id) {
    const at = this._now();
    this._purge(at);
    const firstSeen = this.entries.get(id);
    if (firstSeen !== undefined) {
      this.entries.delete(id);
      this.entries.set(id, firstSeen);
      return true;
    }
    this.entries.set(id, at);
    this._evict();
    return false;
  }

  /**
   * @param {string} id
   * @returns {boolean}
   */
  has(id) {
    this._purge(this._now());
    return this.entries.has(id);
  }

  get size() {
    return this.entries.size;
  }

  /** @param {number} at */
  _purge(at) {
    for (const [id, firstSeen] of this.entries) {
      if (at - firstSeen >= this.ttlMs) {
        this.entries.delete(id);
      }
    }
  }

  _evict() {
    while (this.entries.size > this.max) {
      const oldest = this.entries.keys().next().value;
      if (oldest === undefined) {
        return;
      }
      this.entries.delete(oldest);
    }
  }
}

export default DedupeCache;
