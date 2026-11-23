/**
 * Pure connection state machine for the sidecar (D21/S43).
 *
 * `stopped -> starting -> qr|authenticated -> ready -> disconnected -> starting`
 * and any state may be stopped explicitly. Illegal transitions throw so a
 * programming error never silently reports a wrong connection state.
 */

/** @typedef {"stopped"|"starting"|"qr"|"authenticated"|"ready"|"disconnected"} ConnectionStatus */

/** @type {Record<ConnectionStatus, ConnectionStatus[]>} */
const ALLOWED = {
  stopped: ["starting"],
  starting: ["qr", "authenticated", "ready", "disconnected", "stopped"],
  qr: ["authenticated", "ready", "disconnected", "stopped"],
  authenticated: ["ready", "disconnected", "stopped"],
  ready: ["disconnected", "stopped"],
  disconnected: ["starting", "stopped"],
};

const READY_RESET_MS = 5 * 60 * 1_000;

export class ConnectionState {
  /**
   * @param {{now?: () => number}} [options]
   */
  constructor(options = {}) {
    /** @type {() => number} */
    this._now = options.now ?? Date.now;
    /** @type {ConnectionStatus} */
    this.state = "stopped";
    this.since = this._now();
    /** @type {number|null} */
    this.readyAt = null;
    this.reconnectAttempts = 0;
    /** @type {string|null} */
    this.qrDataUrl = null;
    /** @type {number|null} */
    this.qrUpdatedAt = null;
    /** @type {{phone_last4?: string}|null} */
    this.me = null;
    /** @type {string|null} */
    this.detail = null;
  }

  /**
   * @param {ConnectionStatus} next
   * @param {number} [at]
   * @returns {ConnectionStatus}
   */
  transition(next, at = this._now()) {
    if (!ALLOWED[this.state].includes(next)) {
      throw new Error(`illegal transition: ${this.state} -> ${next}`);
    }
    this.state = next;
    this.since = at;
    this.detail = null;
    if (next === "ready") {
      this.readyAt = at;
      this.qrDataUrl = null;
      this.qrUpdatedAt = null;
    }
    return this.state;
  }

  /**
   * @param {string} dataUrl
   * @param {number} [at]
   */
  setQr(dataUrl, at = this._now()) {
    this.qrDataUrl = dataUrl;
    this.qrUpdatedAt = at;
    if (this.state !== "qr") {
      this.transition("qr", at);
    }
  }

  /**
   * @param {{phone_last4?: string}|null} me
   * @param {number} [at]
   */
  setReady(me, at = this._now()) {
    if (this.state !== "ready") {
      this.transition("ready", at);
    }
    this.me = me;
  }

  noteReconnectAttempt() {
    this.reconnectAttempts += 1;
  }

  /**
   * Reset the reconnect counter after the connection has been ready for five
   * minutes (D21).
   *
   * @param {number} [at]
   */
  maybeResetReconnectAttempts(at = this._now()) {
    if (this.state === "ready" && this.readyAt !== null && at - this.readyAt >= READY_RESET_MS) {
      this.reconnectAttempts = 0;
    }
  }

  /**
   * @returns {Record<string, unknown>}
   */
  snapshot() {
    return {
      state: this.state,
      qr_data_url: this.qrDataUrl,
      qr_updated_at: this.qrUpdatedAt,
      me: this.me,
      since: this.since,
      reconnect_attempts: this.reconnectAttempts,
      detail: this.detail,
    };
  }
}

export default ConnectionState;
