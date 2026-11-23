import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SimulatorPage } from "./SimulatorPage";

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
        <SimulatorPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const catalog = {
  "GET /api/v1/ready": () =>
    json({ ready: true, checks: {}, model: { ok: true, provider: "fake" }, now: "x" }),
  "GET /api/v1/clock": () => json({ mode: "demo", now: "2026-12-01T09:00:00-05:00" }),
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("SimulatorPage states", () => {
  it("renders a layout skeleton while the catalog loads", () => {
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () => new Promise<Response>(() => {}),
      "GET /api/v1/channels/simulator/scenarios": () => new Promise<Response>(() => {}),
      "GET /api/v1/channels/simulator/media-presets": () => new Promise<Response>(() => {}),
    });
    renderPage();
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });

  it("renders empty states when there are no personas or scenarios", async () => {
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () => json({ items: [] }),
      "GET /api/v1/channels/simulator/scenarios": () => json({ items: [] }),
      "GET /api/v1/channels/simulator/media-presets": () =>
        json({ voice: [], files: [], location: [] }),
    });
    renderPage();
    expect(await screen.findByText("No hay escenarios disponibles.")).toBeInTheDocument();
    expect(screen.getAllByText("Aún no hay conversación.").length).toBeGreaterThan(0);
  });

  it("renders an error banner with retry when the catalog fails", async () => {
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () =>
        json({ error: { code: "boom", message: "boom" } }, 500),
      "GET /api/v1/channels/simulator/scenarios": () =>
        json({ error: { code: "boom", message: "boom" } }, 500),
      "GET /api/v1/channels/simulator/media-presets": () =>
        json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderPage();
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("restores quick replies stored in message metadata", async () => {
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () =>
        json({
          items: [
            { id: "P0002", name: "Carlos Mejía", phone: "+593 99 000 1002", branch: "URD" },
          ],
        }),
      "GET /api/v1/channels/simulator/scenarios": () => json({ items: [] }),
      "GET /api/v1/channels/simulator/media-presets": () =>
        json({ voice: [], files: [], location: [] }),
      "GET /api/v1/conversations": () =>
        json({
          items: [
            {
              id: "conv_01",
              channel: "simulator",
              external_chat_id: "sim:593990001002",
              status: "bot",
            },
          ],
          next_cursor: null,
        }),
      "GET /api/v1/conversations/conv_01/messages": () =>
        json({
          items: [
            {
              id: "msg_01",
              conversation_id: "conv_01",
              direction: "out",
              sender: "agent",
              kind: "text",
              body: "Recordatorio de su cita.",
              meta: { quick_replies: ["Confirmar", "Reprogramar", "Cancelar"] },
              created_at: "2026-12-01T10:00:00-05:00",
            },
          ],
          next_cursor: null,
        }),
      "GET /api/v1/conversations/conv_01": () =>
        json({
          id: "conv_01",
          channel: "simulator",
          status: "bot",
          verification: { status: "anonymous", patient_id: null },
          patient: null,
        }),
    });
    renderPage();
    expect(await screen.findByRole("button", { name: "Confirmar" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reprogramar" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
  });

  it("selects the P0002 persona and renders the phone frame", async () => {
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () =>
        json({
          items: [
            { id: "P0001", name: "María Ortiz", phone: "+593 99 000 1001", branch: "URD" },
            { id: "P0002", name: "Carlos Mejía", phone: "+593 99 000 1002", branch: "URD" },
          ],
        }),
      "GET /api/v1/channels/simulator/scenarios": () =>
        json({
          items: [
            {
              id: "agendar_con_verificacion",
              title: "Agendar con verificación",
              description: "Reserva una limpieza.",
              persona: "P0002",
              fake_script: "demo_booking",
              messages: [{ text: "Hola", delay_ms: 0 }],
            },
          ],
        }),
      "GET /api/v1/channels/simulator/media-presets": () =>
        json({ voice: [], files: [], location: [] }),
    });
    renderPage();
    expect(await screen.findByTestId("phone-frame")).toBeInTheDocument();
    expect(screen.getByText("Agendar con verificación")).toBeInTheDocument();
  });
});
