/**
 * Hand-operated WaClient test double used by the server and forwarder tests.
 * It records every interaction and can be put into a non-ready state.
 */

/** @typedef {(payload?: any) => void} Handler */

export class FakeWaClient {
  /**
   * @param {{ready?: boolean, messageId?: string}} [options]
   */
  constructor(options = {}) {
    this.ready = options.ready ?? true;
    this.messageId = options.messageId ?? "wamid-fake-1";
    /** @type {Map<string, Handler[]>} */
    this.handlers = new Map();
    /** @type {{chatId: string, text: string}[]} */
    this.sent = [];
    /** @type {string[]} */
    this.calls = [];
    this.initialized = 0;
    this.destroyed = 0;
    this.loggedOut = 0;
    /** @type {any} */
    this.me = { phone_last4: "0100" };
  }

  /**
   * @param {string} event
   * @param {Handler} handler
   */
  on(event, handler) {
    const current = this.handlers.get(event) ?? [];
    current.push(handler);
    this.handlers.set(event, current);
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

  async initialize() {
    this.initialized += 1;
    if (this.ready) {
      await this.emit("ready");
    }
  }

  async destroy() {
    this.destroyed += 1;
  }

  async logout() {
    this.loggedOut += 1;
  }

  /**
   * @param {string} chatId
   * @param {string} text
   */
  async sendMessage(chatId, text) {
    this.calls.push(`send:${chatId}`);
    this.sent.push({ chatId, text });
    return { id: { _serialized: this.messageId } };
  }

  /** @param {string} chatId */
  async sendTyping(chatId) {
    this.calls.push(`typing:${chatId}`);
  }

  /** @param {string} chatId */
  async clearTyping(chatId) {
    this.calls.push(`clear:${chatId}`);
  }

  /** @param {any} message */
  async downloadMedia(message) {
    return message.downloadMedia ? message.downloadMedia() : null;
  }

  getState() {
    return this.ready ? "ready" : "starting";
  }

  getMe() {
    return this.me;
  }
}

export default FakeWaClient;
