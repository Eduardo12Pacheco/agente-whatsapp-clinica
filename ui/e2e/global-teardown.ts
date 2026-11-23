import { readFile, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const SERVER_FILE = fileURLToPath(new URL("./.auth/server.json", import.meta.url));

/** Stop the shared server started by global setup and remove its temp home. */
export default async function globalTeardown(): Promise<void> {
  let state: { pid: number; home: string } | null = null;
  try {
    state = JSON.parse(await readFile(SERVER_FILE, "utf8")) as { pid: number; home: string };
  } catch {
    return;
  }
  if (!state) return;
  try {
    if (process.platform !== "win32") process.kill(-state.pid, "SIGTERM");
    else process.kill(state.pid, "SIGTERM");
  } catch {
    // already stopped
  }
  await rm(state.home, { recursive: true, force: true });
  await rm(SERVER_FILE, { force: true });
}
