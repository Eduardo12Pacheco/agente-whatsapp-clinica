/** Typed fetch wrapper for the versioned API (D29). */

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

/** Double-submit CSRF token mirrored in the non-HttpOnly cookie by the API. */
export function csrfTokenFromCookie(): string | null {
  const match = document.cookie.match(/(?:^|;\s*)clinic_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1] ?? "") : null;
}

export type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
};

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${API_BASE}${normalized}`, window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "")
        url.searchParams.set(key, String(value));
    }
  }
  return `${url.pathname}${url.search}`;
}

/** Perform a request and raise `ApiError` with the API error envelope. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, query, headers, method = "GET", ...rest } = options;
  const unsafe = !["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase());
  const requestHeaders = new Headers(headers);
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders.set("Content-Type", "application/json");
  }
  if (body !== undefined && body instanceof FormData) {
    // let the browser set the multipart boundary
  }
  requestHeaders.set("Accept", "application/json");
  if (unsafe) {
    const token = csrfTokenFromCookie();
    if (token) requestHeaders.set("X-CSRF-Token", token);
  }
  const response = await fetch(buildUrl(path, query), {
    ...rest,
    method,
    credentials: "same-origin",
    headers: requestHeaders,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = text;
    }
  }
  if (!response.ok) {
    const envelope = payload as {
      error?: { code?: string; message?: string; details?: Record<string, unknown> };
    } | null;
    throw new ApiError(
      response.status,
      envelope?.error?.code ?? "request_failed",
      envelope?.error?.message ?? response.statusText,
      envelope?.error?.details ?? {},
    );
  }
  return payload as T;
}
