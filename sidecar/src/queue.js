/**
 * Per-chat serial queue (S42): events of one WhatsApp chat are forwarded one
 * at a time, waiting for the previous HTTP response; different chats proceed
 * independently.
 */

export class SerialQueue {
  constructor() {
    /** @type {Map<string, Promise<void>>} */
    this.tails = new Map();
  }

  /**
   * @template T
   * @param {string} key
   * @param {() => Promise<T>|T} task
   * @returns {Promise<T>}
   */
  run(key, task) {
    const previous = this.tails.get(key) ?? Promise.resolve();
    const result = previous.then(() => task());
    const guard = result.then(
      () => undefined,
      () => undefined,
    );
    this.tails.set(key, guard);
    return result.finally(() => {
      if (this.tails.get(key) === guard) {
        this.tails.delete(key);
      }
    });
  }

  /**
   * @returns {Promise<void>}
   */
  async idle() {
    while (this.tails.size > 0) {
      await Promise.all([...this.tails.values()]);
    }
  }

  get size() {
    return this.tails.size;
  }
}

export default SerialQueue;
