import { describe, expect, it } from "vitest";

import { normalizeMessage, receivedAt } from "../src/normalize.js";
import { mockMessageFor } from "./fakes/messages.js";

const NOW = () => new Date("2026-12-01T14:00:00Z");

describe("webjs inbound normaliser", () => {
  for (const fixture of [
    "text",
    "voice",
    "image",
    "sticker",
    "document",
    "location",
    "other",
    "duplicate",
  ]) {
    it(`matches the shared ${fixture} contract fixture`, async () => {
      const { payload, message } = await mockMessageFor(fixture);
      const normalized = await normalizeMessage(message, { now: NOW });
      expect(normalized).toEqual(payload);
    });
  }

  it("formats receive timestamps in Guayaquil time with an offset", async () => {
    expect(receivedAt(new Date("2026-12-01T14:00:00Z"))).toBe("2026-12-01T09:00:00-05:00");
    expect(receivedAt(new Date("2026-12-01T05:30:00Z"))).toBe("2026-12-01T00:30:00-05:00");
  });

  it("ignores own messages, status broadcasts and groups", async () => {
    const { message } = await mockMessageFor("text");
    expect(await normalizeMessage({ ...message, fromMe: true }, { now: NOW })).toBeNull();
    expect(
      await normalizeMessage(
        { ...message, from: "status@broadcast", isStatus: true },
        { now: NOW },
      ),
    ).toBeNull();
    expect(
      await normalizeMessage({ ...message, from: "120363000000000000@g.us" }, { now: NOW }),
    ).toBeNull();
    expect(
      await normalizeMessage(
        { ...message, getChat: async () => ({ isGroup: true }) },
        { now: NOW },
      ),
    ).toBeNull();
  });

  it("uses a null sender phone when WhatsApp exposes an @lid identifier", async () => {
    const { message } = await mockMessageFor("text");
    const normalized = await normalizeMessage(
      {
        ...message,
        from: "123456789012345@lid",
        getContact: async () => ({ number: null, pushname: "María Ortiz" }),
      },
      { now: NOW },
    );
    expect(normalized?.chat_id).toBe("123456789012345@lid");
    expect(normalized?.sender_phone).toBeNull();
  });

  it("falls back to the chat digits when the contact number is missing", async () => {
    const { message } = await mockMessageFor("text");
    const normalized = await normalizeMessage(
      {
        ...message,
        getContact: async () => ({ number: null, pushname: "María Ortiz" }),
      },
      { now: NOW },
    );
    expect(normalized?.sender_phone).toBe("+593990001001");
  });

  it("never downloads images, stickers or documents", async () => {
    for (const fixture of ["image", "sticker", "document"]) {
      const { message } = await mockMessageFor(fixture);
      const normalized = await normalizeMessage(message, { now: NOW });
      expect(normalized?.media?.data_b64).toBeNull();
      expect(normalized?.media?.too_large).toBe(false);
    }
  });

  it("marks voice notes above 2 MB as too large without downloading", async () => {
    const { message } = await mockMessageFor("voice");
    let downloaded = false;
    const normalized = await normalizeMessage(
      {
        ...message,
        _data: { ...message._data, size: 2 * 1024 * 1024 + 1 },
        downloadMedia: async () => {
          downloaded = true;
          return null;
        },
      },
      { now: NOW },
    );
    expect(downloaded).toBe(false);
    expect(normalized?.media?.data_b64).toBeNull();
    expect(normalized?.media?.too_large).toBe(true);
  });

  it("maps unsupported library types to the other contract type", async () => {
    const { message } = await mockMessageFor("text");
    const normalized = await normalizeMessage(
      { ...message, type: "poll_creation", body: undefined, _data: {} },
      { now: NOW },
    );
    expect(normalized?.type).toBe("other");
    expect(normalized?.text).toBeNull();
  });
});
