import { describe, expect, it } from "vitest";

import { SerialQueue } from "../src/queue.js";

/** @param {number} ms */
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

describe("per-chat serial queue", () => {
  it("preserves order for one chat even with random delays", async () => {
    const queue = new SerialQueue();
    /** @type {number[]} */
    const seen = [];
    const delays = [30, 0, 10, 0, 20];
    await Promise.all(
      delays.map((delay, index) =>
        queue.run("chat-a", async () => {
          await wait(delay);
          seen.push(index);
        }),
      ),
    );
    expect(seen).toEqual([0, 1, 2, 3, 4]);
  });

  it("interleaves two chats independently", async () => {
    const queue = new SerialQueue();
    /** @type {string[]} */
    const seen = [];
    const first = queue.run("chat-a", async () => {
      await wait(20);
      seen.push("a1");
    });
    const second = queue.run("chat-b", async () => {
      await wait(1);
      seen.push("b1");
    });
    const third = queue.run("chat-a", async () => {
      seen.push("a2");
    });
    await Promise.all([first, second, third]);
    expect(seen[0]).toBe("b1");
    expect(seen.slice(1)).toEqual(["a1", "a2"]);
  });

  it("continues after a rejected task", async () => {
    const queue = new SerialQueue();
    await expect(
      queue.run("chat-a", async () => {
        throw new Error("boom");
      }),
    ).rejects.toThrow("boom");
    await expect(queue.run("chat-a", async () => "ok")).resolves.toBe("ok");
  });

  it("reports idle only after every chat drains", async () => {
    const queue = new SerialQueue();
    const pending = queue.run("chat-a", () => wait(10));
    await queue.idle();
    await pending;
    expect(queue.size).toBe(0);
  });
});
