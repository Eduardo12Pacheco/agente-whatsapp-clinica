import { spawn, type ChildProcess } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export type Credentials = Record<
  "recepcion" | "clinician" | "admin",
  { username: string; password: string }
>;

export type ServerHandle = {
  baseURL: string;
  port: number;
  home: string;
  pid: number;
  credentials: Credentials;
  stop: () => Promise<void>;
};

const REPO_ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const DEMO_USER = /DEMO_USER username=(\S+) role=(\S+) password=(\S+)/g;

function parseUsers(output: string): Partial<Credentials> {
  const users: Partial<Credentials> = {};
  for (const match of output.matchAll(DEMO_USER)) {
    const username = match[1];
    const role = match[2];
    const password = match[3];
    if (
      username &&
      role &&
      password &&
      (role === "recepcion" || role === "clinician" || role === "admin")
    ) {
      users[role] = { username, password };
    }
  }
  return users;
}

async function waitForHealth(baseURL: string, timeoutMs = 90_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${baseURL}/api/v1/health`);
      if (response.ok) return;
    } catch {
      // server not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`server at ${baseURL} did not become healthy within ${timeoutMs} ms`);
}

/**
 * Start an isolated `clinic-wa serve --demo --fake` for one spec file (A2).
 * Every call uses a fresh temporary home; callers must `stop()` in `afterAll`.
 */
export async function startServer(
  options: { port: number; timeoutMs?: number } = { port: 21033 },
): Promise<ServerHandle> {
  const baseURL = `http://127.0.0.1:${options.port}`;
  try {
    const occupied = await fetch(`${baseURL}/api/v1/health`);
    if (occupied.ok)
      throw new Error(`port ${options.port} already has a healthy server; stop it first`);
  } catch (error) {
    if (error instanceof Error && error.message.includes("already has")) throw error;
  }
  const home = await mkdtemp(join(tmpdir(), "clinic-wa-e2e-"));
  const child: ChildProcess = spawn(
    "uv",
    [
      "run",
      "clinic-wa",
      "serve",
      "--demo",
      "--fake",
      "--port",
      String(options.port),
      "--home",
      home,
    ],
    {
      cwd: REPO_ROOT,
      detached: process.platform !== "win32",
      env: { ...process.env, CLINIC_LOG_LEVEL: "INFO" },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  let output = "";
  child.stdout?.on("data", (chunk: Buffer) => {
    output += chunk.toString();
  });
  child.stderr?.on("data", (chunk: Buffer) => {
    output += chunk.toString();
  });
  const pid = child.pid;
  if (pid === undefined) throw new Error("failed to spawn clinic-wa serve");

  const stop = async () => {
    try {
      if (process.platform !== "win32") process.kill(-pid, "SIGTERM");
      else child.kill("SIGTERM");
    } catch {
      // already gone
    }
    const deadline = Date.now() + 10_000;
    while (child.exitCode === null && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    if (child.exitCode === null) {
      try {
        if (process.platform !== "win32") process.kill(-pid, "SIGKILL");
        else child.kill("SIGKILL");
      } catch {
        // already gone
      }
    }
    await rm(home, { recursive: true, force: true });
  };

  try {
    await waitForHealth(baseURL, options.timeoutMs);
    const users = parseUsers(output);
    if (!users.recepcion || !users.clinician || !users.admin) {
      throw new Error(`demo users were not printed by the server:\n${output.slice(-4000)}`);
    }
    return { baseURL, port: options.port, home, pid, credentials: users as Credentials, stop };
  } catch (error) {
    await stop();
    throw error;
  }
}

/** Read the credentials file written by global setup. */
export async function readCredentials(): Promise<Credentials> {
  const path = fileURLToPath(new URL("../.auth/credentials.json", import.meta.url));
  return JSON.parse(await readFile(path, "utf8")) as Credentials;
}
