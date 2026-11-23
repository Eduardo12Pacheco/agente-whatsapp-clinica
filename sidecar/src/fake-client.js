/**
 * Deterministic fake WhatsApp client used when `SIDECAR_FAKE_WA=1` (T15). It
 * emits `qr` immediately, `authenticated` after 1.5 s and `ready` after 3 s,
 * never echoes inbound messages and records outbound sends for the signed
 * `/v1/_debug/sent` endpoint.
 */

const QR_VALUE = "FAKE-WA-QR-clinic-wa";
const DEFAULT_DELAYS = { qr: 0, authenticated: 1_500, ready: 3_000 };

/**
 * @typedef {(payload?: any) => void|Promise<void>} FakeHandler
 */

export class FakeWaClient {
  /**
   * @param {{delays?: Partial<typeof DEFAULT_DELAYS>, timers?: {setTimeout: typeof setTimeout, clearTimeout: typeof clearTimeout}, logger?: any}} [options]
   */
  constructor(options = {}) {
    this.delays = { ...DEFAULT_DELAYS, ...(options.delays ?? {}) };
    this.timers = options.timers ?? { setTimeout, clearTimeout };
    this.logger = options.logger ?? null;
    /** @type {Map<string, FakeHandler[]>} */
    this.handlers = new Map();
    /** @type {NodeJS.Timeout[]} */
    this.pending = [];
    /** @type {{chatId: string, text: string}[]} */
    this.sent = [];
    /** @type {string[]} */
    this.calls = [];
    this.state = "stopped";
    this.counter = 0;
  }

  /**
   * @param {string} event
   * @param {FakeHandler} handler
   */
  on(event, handler) {
    const current = this.handlers.get(event) ?? [];
    current.push(handler);
    this.handlers.set(event, current);
  }

  async initialize() {
    if (this.state !== "stopped" && this.state !== "disconnected") {
      return;
    }
    this.state = "starting";
    this._schedule(() => this.emit("authenticated"), this.delays.authenticated);
    this._schedule(() => {
      this.state = "ready";
      return this.emit("ready");
    }, this.delays.ready);
    await this.emit("qr", QR_VALUE);
  }

  async destroy() {
    for (const timer of this.pending.splice(0)) {
      this.timers.clearTimeout(timer);
    }
    this.state = "stopped";
  }

  async logout() {
    await this.destroy();
  }

  /**
   * @param {string} chatId
   * @param {string} text
   * @returns {Promise<{id: {_serialized: string}}>}
   */
  async sendMessage(chatId, text) {
    if (this.state !== "ready") {
      throw new Error("not_ready");
    }
    this.counter += 1;
    this.sent.push({ chatId, text });
    return { id: { _serialized: `false_${chatId}_fake_${this.counter}` } };
  }

  /** @param {string} chatId */
  async sendTyping(chatId) {
    this.calls.push(`typing:${chatId}`);
  }

  /** @param {string} chatId */
  async clearTyping(chatId) {
    this.calls.push(`clear:${chatId}`);
  }

  async downloadMedia() {
    return null;
  }

  getState() {
    return this.state;
  }

  getMe() {
    return this.state === "ready" ? { phone_last4: "0100" } : null;
  }

  /**
   * @param {string} event
   * @param {any} [payload]
   */
  async emit(event, payload) {
    for (const handler of this.handlers.get(event) ?? []) {
      await handler(payload);
    }
  }

  /**
   * @param {() => void|Promise<void>} callback
   * @param {number} delay
   */
  _schedule(callback, delay) {
    const timer = this.timers.setTimeout(() => {
      void callback();
    }, delay);
    this.pending.push(timer);
  }
}

export default FakeWaClient;
