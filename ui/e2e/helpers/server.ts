import { spawn, type ChildProcess } from "node:child_process";
import { createHash, createHmac } from "node:crypto";
import { existsSync } from "node:fs";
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
  sidecarPid?: number;
  credentials: Credentials;
  stop: () => Promise<void>;
};

export type StartServerOptions = {
  port: number;
  timeoutMs?: number;
  /** Start the real Node sidecar in fake mode and enable CLINIC_WEBJS_* (T19). */
  webjs?: boolean;
};

const REPO_ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const DEMO_USER = /DEMO_USER username=(\S+) role=(\S+) password=(\S+)/g;
const SIDECAR_PORT = 21032;
const SIDECAR_SECRET = "e2e-secret";
const SIDECAR_URL = `http://127.0.0.1:${SIDECAR_PORT}`;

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

async function waitForHealth(
  url: string,
  timeoutMs = 90_000,
  path = "/api/v1/health",
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${url}${path}`);
      if (response.ok) return;
    } catch {
      // server not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`server at ${url} did not become healthy within ${timeoutMs} ms`);
}

/** Install the sidecar's locked dependencies once (Chromium download skipped). */
async function ensureSidecarDependencies(): Promise<void> {
  if (existsSync(join(REPO_ROOT, "sidecar", "node_modules"))) return;
  await new Promise<void>((resolve, reject) => {
    const child = spawn("npm", ["--prefix", "sidecar", "ci"], {
      cwd: REPO_ROOT,
      env: { ...process.env, PUPPETEER_SKIP_DOWNLOAD: "1" },
      stdio: ["ignore", "ignore", "inherit"],
    });
    child.on("error", reject);
    child.on("exit", (code) => {
      if (code === 0) resolve();
      else reject(new Error(`npm --prefix sidecar ci exited with ${code}`));
    });
  });
}

function signedHeaders(method: string, path: string, body: string) {
  const timestamp = String(Math.floor(Date.now() / 1000));
  const bodyHash = createHash("sha256").update(body).digest("hex");
  const canonical = `v1\n${timestamp}\n${method}\n${path}\n${bodyHash}`;
  const signature = createHmac("sha256", SIDECAR_SECRET).update(canonical).digest("hex");
  return {
    "X-Clinic-Timestamp": timestamp,
    "X-Clinic-Signature": `v1=${signature}`,
    "Content-Type": "application/json",
  };
}

/**
 * Start the real sidecar in fake mode (T15) and reset it to `stopped` so the
 * link flow starts from the QR state regardless of how long the test took.
 */
async function startSidecar(
  dataDir: string,
  pythonBaseUrl: string,
): Promise<{ pid: number; child: ChildProcess }> {
  const child: ChildProcess = spawn("node", ["sidecar/src/main.js"], {
    cwd: REPO_ROOT,
    detached: process.platform !== "win32",
    env: {
      ...process.env,
      SIDECAR_FAKE_WA: "1",
      SIDECAR_SECRET,
      SIDECAR_PORT: String(SIDECAR_PORT),
      SIDECAR_DATA_DIR: dataDir,
      PYTHON_BASE_URL: pythonBaseUrl,
      SIDECAR_LOG_LEVEL: "error",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  const pid = child.pid;
  if (pid === undefined) throw new Error("failed to spawn the whatsapp sidecar");
  try {
    await waitForHealth(SIDECAR_URL, 30_000, "/v1/health");
    const body = "";
    const response = await fetch(`${SIDECAR_URL}/v1/unlink`, {
      method: "POST",
      headers: signedHeaders("POST", "/v1/unlink", body),
      body,
    });
    if (!response.ok) {
      throw new Error(`sidecar unlink failed: ${response.status} ${await response.text()}`);
    }
    return { pid, child };
  } catch (error) {
    await stopProcess(pid, child);
    throw error;
  }
}

async function stopProcess(pid: number | undefined, child: ChildProcess | undefined) {
  if (!child || pid === undefined) return;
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
}

/**
 * Start an isolated `clinic-wa serve --demo --fake` for one spec file (A2).
 * With `webjs: true` the real Node sidecar runs in fake mode on 21032 next to
 * the app, exactly as described in T19. Every call uses a fresh temporary home;
 * callers must `stop()` in `afterAll`.
 */
export async function startServer(options: StartServerOptions): Promise<ServerHandle> {
  const baseURL = `http://127.0.0.1:${options.port}`;
  try {
    const occupied = await fetch(`${baseURL}/api/v1/health`);
    if (occupied.ok)
      throw new Error(`port ${options.port} already has a healthy server; stop it first`);
  } catch (error) {
    if (error instanceof Error && error.message.includes("already has")) throw error;
  }
  const home = await mkdtemp(join(tmpdir(), "clinic-wa-e2e-"));
  let sidecar: ChildProcess | undefined;
  let sidecarPid: number | undefined;
  const env: NodeJS.ProcessEnv = { ...process.env, CLINIC_LOG_LEVEL: "INFO" };

  try {
    if (options.webjs) {
      await ensureSidecarDependencies();
      const started = await startSidecar(join(home, "sidecar"), baseURL);
      sidecar = started.child;
      sidecarPid = started.pid;
      Object.assign(env, {
        CLINIC_WEBJS_ENABLED: "true",
        CLINIC_WEBJS_SIDECAR_URL: SIDECAR_URL,
        CLINIC_WEBJS_SHARED_SECRET: SIDECAR_SECRET,
      });
    }
  } catch (error) {
    await rm(home, { recursive: true, force: true });
    throw error;
  }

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
      env,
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
    await stopProcess(sidecarPid, sidecar);
    await stopProcess(pid, child);
    await rm(home, { recursive: true, force: true });
  };

  try {
    await waitForHealth(baseURL, options.timeoutMs);
    const users = parseUsers(output);
    if (!users.recepcion || !users.clinician || !users.admin) {
      throw new Error(`demo users were not printed by the server:\n${output.slice(-4000)}`);
    }
    return {
      baseURL,
      port: options.port,
      home,
      pid,
      sidecarPid,
      credentials: users as Credentials,
      stop,
    };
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
