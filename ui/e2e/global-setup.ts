import { mkdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { request } from "@playwright/test";

import { startServer, type Credentials } from "./helpers/server";

const AUTH_DIR = fileURLToPath(new URL("./.auth", import.meta.url));
const SERVER_FILE = join(AUTH_DIR, "server.json");
const CREDENTIALS_FILE = join(AUTH_DIR, "credentials.json");

/** Start the shared read-only server and persist API sessions for each role. */
export default async function globalSetup(): Promise<void> {
  await rm(AUTH_DIR, { recursive: true, force: true });
  await mkdir(AUTH_DIR, { recursive: true });
  const server = await startServer({ port: 21030, timeoutMs: 120_000 });
  try {
    await writeFile(SERVER_FILE, JSON.stringify({ pid: server.pid, home: server.home }), "utf8");
    await writeFile(CREDENTIALS_FILE, JSON.stringify(server.credentials, null, 2), "utf8");
    for (const role of ["recepcion", "clinician", "admin"] as const) {
      const credentials = (server.credentials as Credentials)[role];
      const api = await request.newContext({ baseURL: server.baseURL });
      const response = await api.post("/api/v1/auth/login", { data: credentials });
      if (!response.ok()) {
        throw new Error(`login failed for ${role}: ${response.status()} ${await response.text()}`);
      }
      await api.storageState({ path: join(AUTH_DIR, `${role}.json`) });
      await api.dispose();
    }
  } catch (error) {
    await server.stop();
    throw error;
  }
}
