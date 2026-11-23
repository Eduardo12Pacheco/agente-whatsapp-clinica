/**
 * Builds the mocked whatsapp-web.js messages that the normaliser tests feed in.
 * The shape follows the library's documented `message` object closely enough
 * (`_data`, `id._serialized`, `getContact`, `getChat`, `downloadMedia`).
 */
import { readContract } from "../helpers.js";

/**
 * @param {string} fixture
 * @returns {Promise<any>}
 */
export async function mockMessageFor(fixture) {
  const payload = await readContract(`inbound/${fixture}.json`);
  /** @type {Record<string, any>} */
  const data = {
    id: { _serialized: payload.event_id },
    from: payload.chat_id,
    fromMe: false,
    isStatus: false,
    timestamp: payload.timestamp,
    getContact: async () => ({
      number: payload.sender_phone ? payload.sender_phone.replace("+", "") : null,
      pushname: payload.push_name,
      isGroup: false,
    }),
    getChat: async () => ({ isGroup: false }),
  };
  const type = payload.type;
  if (type === "text") {
    data.type = "chat";
    data.body = payload.text;
  } else if (type === "voice") {
    data.type = "ptt";
    data.hasMedia = true;
    data._data = {
      mimetype: payload.media.mimetype,
      duration: payload.media.seconds,
    };
    data.downloadMedia = async () => ({
      mimetype: payload.media.mimetype,
      data: payload.media.data_b64,
    });
  } else if (type === "image" || type === "sticker" || type === "document") {
    data.type = type;
    data.hasMedia = true;
    data._data = {
      mimetype: payload.media.mimetype,
      size: payload.media.size,
    };
    data.downloadMedia = async () => {
      throw new Error("images must never be downloaded");
    };
  } else if (type === "location") {
    data.type = "location";
    data._data = {
      lat: payload.location.latitude,
      lng: payload.location.longitude,
      description: payload.location.label,
    };
  } else {
    // `other.json` is the contract for a library video message: unsupported
    // types are forwarded as `other` (S46) while media metadata is preserved.
    data.type = payload.type === "other" ? "video" : payload.type;
    data.hasMedia = Boolean(payload.media);
    data._data = payload.media
      ? {
          mimetype: payload.media.mimetype,
          size: payload.media.size,
          duration: payload.media.seconds,
        }
      : {};
    data.downloadMedia = async () => {
      throw new Error("unsupported media must never be downloaded");
    };
  }
  return { payload, message: data };
}
