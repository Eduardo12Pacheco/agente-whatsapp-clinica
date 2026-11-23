/**
 * The only module that imports `whatsapp-web.js` (D21). Everything else talks
 * to the `WaClient` interface so Baileys or the Cloud API can replace it.
 */
import wweb from "whatsapp-web.js";

/**
 * @typedef {Object} WaClient
 * @property {(event: string, handler: (payload?: any) => void|Promise<void>) => void} on
 * @property {() => Promise<void>} initialize
 * @property {() => Promise<void>} destroy
 * @property {() => Promise<void>} logout
 * @property {(chatId: string, text: string) => Promise<{id: {_serialized: string}}>} sendMessage
 * @property {(chatId: string) => Promise<void>} sendTyping
 * @property {(chatId: string) => Promise<void>} clearTyping
 * @property {(message: any) => Promise<any>} downloadMedia
 * @property {() => string} getState
 * @property {() => {phone_last4?: string}|null} [getMe]
 */

const { Client, LocalAuth } = wweb;

/**
 * @param {import("./config.js").SidecarConfig} config
 * @returns {Record<string, any>}
 */
export function buildClientOptions(config) {
  const args = [];
  if (config.noSandbox) {
    args.push(
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--disable-dev-shm-usage",
      "--disable-gpu",
    );
  }
  return {
    authStrategy: new LocalAuth({ dataPath: `${config.dataDir}/session` }),
    puppeteer: {
      headless: true,
      args,
      ...(config.puppeteerExecutablePath
        ? { executablePath: config.puppeteerExecutablePath }
        : {}),
    },
    takeoverOnConflict: false,
  };
}

/**
 * @param {import("./config.js").SidecarConfig} config
 * @param {import("pino").Logger} logger
 * @returns {WaClient}
 */
export function createWaClient(config, logger) {
  const client = new Client(buildClientOptions(config));
  client.on("auth_failure", (message) => {
    logger.error({ message: String(message) }, "whatsapp_auth_failure");
  });

  return {
    on(event, handler) {
      client.on(event, handler);
    },
    async initialize() {
      await client.initialize();
    },
    async destroy() {
      await client.destroy();
    },
    async logout() {
      await client.logout();
    },
    async sendMessage(chatId, text) {
      const sent = await client.sendMessage(chatId, text);
      const serialized =
        /** @type {any} */ (sent)?.id?._serialized ??
        /** @type {any} */ (sent)?.id?.id ??
        "";
      return { id: { _serialized: String(serialized) } };
    },
    async sendTyping(chatId) {
      const chat = await client.getChatById(chatId);
      await chat.sendStateTyping();
    },
    async clearTyping(chatId) {
      const chat = await client.getChatById(chatId);
      await chat.clearState();
    },
    async downloadMedia(message) {
      return message.downloadMedia();
    },
    getState() {
      const info = /** @type {any} */ (client).info;
      return info ? "ready" : "starting";
    },
    getMe() {
      const info = /** @type {any} */ (client).info;
      const phone = info?.wid?.user;
      return phone ? { phone_last4: String(phone).slice(-4) } : null;
    },
  };
}

export default createWaClient;
