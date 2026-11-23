import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { loadConfig, resolveSecret } from "../src/config.js";

describe("sidecar configuration", () => {
  it("applies the documented defaults", () => {
    const config = loadConfig({});
    expect(config).toMatchObject({
      host: "127.0.0.1",
      port: 21_010,
      pythonBaseUrl: "http://127.0.0.1:21000",
      noSandbox: false,
      fakeWa: false,
      logLevel: "info",
    });
    expect(config.dataDir.length).toBeGreaterThan(0);
  });

  it("parses explicit environment variables", () => {
    const config = loadConfig({
      SIDECAR_HOST: "0.0.0.0",
      SIDECAR_PORT: "21011",
      PYTHON_BASE_URL: "http://127.0.0.1:21999/",
      SIDECAR_DATA_DIR: "/tmp/clinic-wa-data",
      SIDECAR_NO_SANDBOX: "1",
      SIDECAR_FAKE_WA: "true",
      SIDECAR_LOG_LEVEL: "debug",
      PUPPETEER_EXECUTABLE_PATH: "/usr/bin/chromium",
    });
    expect(config).toMatchObject({
      host: "0.0.0.0",
      port: 21_011,
      pythonBaseUrl: "http://127.0.0.1:21999",
      dataDir: "/tmp/clinic-wa-data",
      noSandbox: true,
      fakeWa: true,
      logLevel: "debug",
      puppeteerExecutablePath: "/usr/bin/chromium",
    });
  });

  it("rejects an invalid port", () => {
    expect(() => loadConfig({ SIDECAR_PORT: "not-a-port" })).toThrow(/SIDECAR_PORT/);
    expect(() => loadConfig({ SIDECAR_PORT: "70000" })).toThrow(/SIDECAR_PORT/);
  });

  it("reads the shared secret from the environment or a file", async () => {
    const dir = await mkdtemp(join(tmpdir(), "clinic-wa-secret-"));
    const file = join(dir, "hmac.key");
    await writeFile(file, "file-secret\n", "utf8");
    expect(resolveSecret({ secret: "env-secret", secretFile: null })).toBe("env-secret");
    expect(resolveSecret({ secret: null, secretFile: file })).toBe("file-secret");
    expect(() => resolveSecret({ secret: null, secretFile: null })).toThrow(/shared secret/i);
  });
});
