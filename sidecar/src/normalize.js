/**
 * whatsapp-web.js message -> `clinic.webjs.inbound/v1` normaliser (D21/S46).
 *
 * Own messages, status broadcasts and group chats are ignored. Media bytes are
 * only transferred for voice notes under the 2 MB limit; images, stickers,
 * documents and videos are metadata only.
 */

const MAX_VOICE_BYTES = 2 * 1024 * 1024;
const GUAYAQUIL_OFFSET_MINUTES = -5 * 60;

/** @type {Record<string, "text"|"voice"|"image"|"sticker"|"document"|"location">} */
const TYPE_MAP = {
  chat: "text",
  text: "text",
  ptt: "voice",
  audio: "voice",
  image: "image",
  sticker: "sticker",
  document: "document",
  location: "location",
};

/**
 * @typedef {Object} InboundContract
 * @property {string} event_id
 * @property {string} chat_id
 * @property {string|null} sender_phone
 * @property {string|null} push_name
 * @property {number} timestamp
 * @property {string} type
 * @property {string|null} text
 * @property {{mimetype: string|null, size: number, seconds: number|null, data_b64: string|null, too_large: boolean}|null} media
 * @property {{latitude: number, longitude: number, label: string|null}|null} location
 * @property {string} received_at
 */

/**
 * @param {Date} date
 * @returns {string} ISO-8601 in America/Guayaquil (UTC-5, no DST)
 */
export function receivedAt(date) {
  const local = new Date(date.getTime() + GUAYAQUIL_OFFSET_MINUTES * 60 * 1_000);
  return `${local.toISOString().slice(0, 19)}-05:00`;
}

/**
 * @param {any} message
 * @param {{now?: () => Date}} [options]
 * @returns {Promise<InboundContract|null>}
 */
export async function normalizeMessage(message, options = {}) {
  const now = options.now ?? (() => new Date());
  if (message === null || message === undefined || message.fromMe === true) {
    return null;
  }
  const chatId = String(message.from ?? "");
  if (
    chatId === "" ||
    chatId === "status@broadcast" ||
    chatId.endsWith("@g.us") ||
    chatId.includes("@broadcast") ||
    message.isStatus === true
  ) {
    return null;
  }
  if (typeof message.getChat === "function") {
    const chat = await message.getChat();
    if (chat?.isGroup === true) {
      return null;
    }
  }

  const type = TYPE_MAP[String(message.type ?? "")] ?? "other";
  const contact = await resolveContact(message);
  const timestamp = resolveTimestamp(message, now());
  return {
    event_id: String(message.id?._serialized ?? message.id ?? ""),
    chat_id: chatId,
    sender_phone: resolvePhone(message, chatId, contact),
    push_name: contact?.pushname ?? field(message, "notifyName") ?? null,
    timestamp,
    type,
    text: type === "text" ? String(message.body ?? "") || null : null,
    media: await resolveMedia(message, type),
    location: type === "location" ? resolveLocation(message) : null,
    received_at: receivedAt(now()),
  };
}

/**
 * @param {any} message
 * @returns {Promise<any>}
 */
async function resolveContact(message) {
  if (typeof message.getContact !== "function") {
    return null;
  }
  try {
    return await message.getContact();
  } catch {
    return null;
  }
}

/**
 * @param {any} message
 * @param {string} chatId
 * @param {any} contact
 * @returns {string|null}
 */
function resolvePhone(message, chatId, contact) {
  const number = contact?.number ? String(contact.number) : "";
  if (number !== "") {
    return `+${number.replace(/\D/g, "")}`;
  }
  if (chatId.endsWith("@c.us")) {
    const digits = chatId.split("@")[0].replace(/\D/g, "");
    return digits === "" ? null : `+${digits}`;
  }
  return null;
}

/**
 * @param {any} message
 * @param {Date} received
 * @returns {number}
 */
function resolveTimestamp(message, received) {
  const raw = Number(message.timestamp);
  return Number.isFinite(raw) && raw > 0 ? raw : Math.floor(received.getTime() / 1_000);
}

/**
 * @param {any} message
 * @param {string} type
 * @returns {Promise<InboundContract["media"]>}
 */
async function resolveMedia(message, type) {
  if (type === "location") {
    return null;
  }
  if (type === "voice") {
    return resolveVoice(message);
  }
  if (!["image", "sticker", "document", "other"].includes(type)) {
    return null;
  }
  if (message.hasMedia !== true && field(message, "size") === undefined) {
    return null;
  }
  const size = Number(field(message, "size") ?? 0);
  return {
    mimetype: field(message, "mimetype") ? String(field(message, "mimetype")) : null,
    size,
    seconds: secondsOf(message),
    data_b64: null,
    too_large: size > MAX_VOICE_BYTES,
  };
}

/**
 * @param {any} message
 * @returns {Promise<InboundContract["media"]>}
 */
async function resolveVoice(message) {
  const declared = field(message, "size");
  const declaredSize = declared === undefined || declared === null ? null : Number(declared);
  if (declaredSize !== null && declaredSize > MAX_VOICE_BYTES) {
    return {
      mimetype: field(message, "mimetype") ? String(field(message, "mimetype")) : null,
      size: declaredSize,
      seconds: secondsOf(message),
      data_b64: null,
      too_large: true,
    };
  }
  let downloaded = null;
  try {
    downloaded =
      typeof message.downloadMedia === "function" ? await message.downloadMedia() : null;
  } catch {
    downloaded = null;
  }
  const bytes = decodeMedia(downloaded);
  const size = declaredSize ?? bytes.length;
  return {
    mimetype:
      downloaded?.mimetype ?? (field(message, "mimetype") ? String(field(message, "mimetype")) : null),
    size,
    seconds: secondsOf(message),
    data_b64: bytes.length > 0 ? Buffer.from(bytes).toString("base64") : null,
    too_large: size > MAX_VOICE_BYTES,
  };
}

/**
 * @param {any} downloaded
 * @returns {Buffer}
 */
function decodeMedia(downloaded) {
  const data = downloaded?.data;
  if (data === undefined || data === null) {
    return Buffer.alloc(0);
  }
  if (Buffer.isBuffer(data)) {
    return data;
  }
  if (data instanceof Uint8Array) {
    return Buffer.from(data);
  }
  return Buffer.from(String(data), "base64");
}

/**
 * @param {any} message
 * @returns {{latitude: number, longitude: number, label: string|null}|null}
 */
function resolveLocation(message) {
  const source = message.location ?? {};
  const latitude = Number(field(message, "lat") ?? source.latitude);
  const longitude = Number(field(message, "lng") ?? source.longitude);
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return null;
  }
  const label =
    field(message, "description") ?? source.label ?? source.description ?? source.name ?? null;
  return { latitude, longitude, label: label === null ? null : String(label) };
}

/**
 * @param {any} message
 * @returns {number|null}
 */
function secondsOf(message) {
  const raw = field(message, "duration") ?? field(message, "seconds");
  if (raw === undefined || raw === null) {
    return null;
  }
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

/**
 * @param {any} message
 * @param {string} key
 * @returns {any}
 */
function field(message, key) {
  return message?._data?.[key] ?? message?.[key];
}

export default normalizeMessage;
