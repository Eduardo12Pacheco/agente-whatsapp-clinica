import type { Page } from "@playwright/test";

import type { ServerHandle } from "./server";

export type Role = "recepcion" | "clinician" | "admin";

/** Log into an isolated e2e server through its API (shares the page cookies). */
export async function apiLogin(
  page: Page,
  server: ServerHandle,
  role: Role = "recepcion",
): Promise<void> {
  const response = await page.request.post(`${server.baseURL}/api/v1/auth/login`, {
    data: server.credentials[role],
  });
  if (!response.ok()) {
    throw new Error(`login failed for ${role}: ${response.status()} ${await response.text()}`);
  }
}

async function csrfToken(
  context: { cookies: (url?: string) => Promise<{ name: string; value: string }[]> },
  baseURL: string,
) {
  const cookies = await context.cookies(baseURL);
  return cookies.find((cookie) => cookie.name === "clinic_csrf")?.value ?? "";
}

/** POST a JSON body through the authenticated console session (CSRF included). */
export async function apiPost<T = unknown>(
  page: Page,
  server: ServerHandle,
  path: string,
  data: unknown = {},
): Promise<T> {
  const token = await csrfToken(page.context(), server.baseURL);
  const response = await page.request.post(`${server.baseURL}/api/v1${path}`, {
    headers: { "X-CSRF-Token": token },
    data,
  });
  if (!response.ok()) {
    throw new Error(`POST ${path} failed: ${response.status()} ${await response.text()}`);
  }
  if (response.status() === 204) return undefined as T;
  return (await response.json()) as T;
}

export type SimulatorPayload = {
  phone: string;
  name?: string;
  text?: string | null;
  attachment?: { kind: string; preset_id: string } | null;
  quick_reply?: string | null;
  scenario_id?: string | null;
  client_message_id?: string | null;
};

/** Post one simulator message with the session CSRF token. */
export async function postSimulator(
  page: Page,
  server: ServerHandle,
  payload: SimulatorPayload,
) {
  const token = await csrfToken(page.context(), server.baseURL);
  const response = await page.request.post(
    `${server.baseURL}/api/v1/channels/simulator/messages`,
    {
      headers: { "X-CSRF-Token": token },
      data: payload,
    },
  );
  if (!response.ok()) {
    throw new Error(`simulator post failed: ${response.status()} ${await response.text()}`);
  }
  return (await response.json()) as {
    conversation_id: string;
    status: string;
    approval: { id: string; rule: string | null } | null;
    replies: { text: string }[];
  };
}
