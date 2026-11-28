import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuditPage } from "./AuditPage";

const auth = vi.hoisted(() => ({ role: "recepcion" }));

vi.mock("@/lib/auth", () => ({
  useAuth: () => ({
    user: { id: "u1", username: "recepcion", role: auth.role, disabled: false, created_at: null },
    demo: true,
    loading: false,
    login: async () => {},
    logout: async () => {},
    refresh: async () => {},
  }),
}));

const conversationId = "conv_01M8S5B64W3HVW4W80W3XFY3EO";

const entry = {
  seq: 3,
  ts: "2026-12-01T09:05:00-05:00",
  actor_type: "agent",
  actor_id: "conversation",
  event: "approval.requested",
  conversation_id: conversationId,
  target: "P0001",
  details: { rule: "cancel_lt_24h" },
  prev_hash: "a".repeat(64),
  hash: "b".repeat(64),
};

const patientEntry = {
  ...entry,
  seq: 4,
  actor_type: "patient",
  actor_id: conversationId,
  event: "message.inbound",
};

type Handler = (url: URL, init?: RequestInit) => Response | Promise<Response>;

function json(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: "",
    text: async () => JSON.stringify(body),
  } as Response;
}

function mockFetch(handlers: Record<string, Handler>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost:3000");
      const method = (init?.method ?? "GET").toUpperCase();
      const handler = handlers[`${method} ${url.pathname}`];
      if (!handler) return json({ error: { code: "unexpected", message: "unexpected" } }, 500);
      return handler(url, init);
    }),
  );
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AuditPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const verifyOk = () => json({ ok: true, count: 1284, first_broken_seq: null, reason: null });
const list =
  (items = [entry]) =>
  () =>
    json({ items, next_cursor: null });

afterEach(() => {
  vi.unstubAllGlobals();
  auth.role = "recepcion";
});

describe("AuditPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch({
      "GET /api/v1/audit": () => new Promise<Response>(() => {}),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();
    expect(screen.getByLabelText("Cargando auditoría")).toBeInTheDocument();
  });

  it("renders the empty state", async () => {
    mockFetch({
      "GET /api/v1/audit": () => json({ items: [], next_cursor: null }),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();
    expect(await screen.findByText("Sin eventos")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch({
      "GET /api/v1/audit": () => json({ error: { code: "boom", message: "boom" } }, 500),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders rows, filters by event and opens the event drawer", async () => {
    const user = userEvent.setup();
    mockFetch({
      "GET /api/v1/audit": list(),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();

    expect(await screen.findByText("Aprobación solicitada")).toBeInTheDocument();
    expect(screen.getByText("approval.requested")).toBeInTheDocument();
    expect(screen.getByText("bbbbbbbb")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Evento"), "approval.requested");
    await waitFor(() => {
      const calls = (fetch as unknown as { mock: { calls: [string][] } }).mock.calls;
      expect(calls.some(([url]) => String(url).includes("event=approval.requested"))).toBe(true);
    });

    await user.click(screen.getByText("approval.requested"));
    expect(await screen.findByText("Evento #3")).toBeInTheDocument();
    expect(screen.getByText(/cancel_lt_24h/)).toBeInTheDocument();
    expect(screen.getByText(entry.hash)).toBeInTheDocument();
  });

  it("shows the chain count but no verify/export controls for recepcion", async () => {
    mockFetch({
      "GET /api/v1/audit": list(),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();
    expect((await screen.findAllByText("1 eventos")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Verificar cadena" })).not.toBeInTheDocument();
    expect(screen.queryByText("Exportar CSV")).not.toBeInTheDocument();
  });

  it("shows verify and export controls for admins", async () => {
    auth.role = "admin";
    mockFetch({
      "GET /api/v1/audit": list(),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();
    expect(await screen.findByText("Cadena íntegra · 1.284 eventos")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verificar cadena" })).toBeInTheDocument();
    expect(screen.getByText("Exportar CSV")).toBeInTheDocument();
  });

  it("shortens conversation and hash ids with tooltip and copy (DESIGN §9)", async () => {
    mockFetch({
      "GET /api/v1/audit": list(),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();

    const shortConversation = await screen.findByTitle(conversationId);
    expect(shortConversation).toHaveTextContent("conv_01M");
    expect(screen.queryByText(conversationId)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "conv_01M" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "bbbbbbbb" })).toBeInTheDocument();
  });

  it("never shows the conversation id as the patient actor", async () => {
    mockFetch({
      "GET /api/v1/audit": list([patientEntry]),
      "GET /api/v1/audit/verify": verifyOk,
    });
    renderPage();

    expect(await screen.findByText("message.inbound")).toBeInTheDocument();
    expect(screen.getByText("Paciente")).toBeInTheDocument();
    expect(screen.queryByText(conversationId)).not.toBeInTheDocument();
  });
});
