import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
          items: [{ id: "P0002", name: "Carlos Mejía", phone: "+593 99 000 1002", branch: "URD" }],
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
      "GET /api/v1/approvals": () => json({ items: [], next_cursor: null }),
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

  it("feeds the operator panel from the turn and approves inline", async () => {
    const approval = {
      id: "apr_01",
      conversation_id: "conv_01",
      tool: "cancel_appointment",
      args: { appointment_id: "appt_1" },
      patient_id: "P0001",
      risk: "high",
      rule: "cancel_lt_24h",
      description:
        "Cancelar cita del 2 dic 10:00 — Limpieza dental (profilaxis) — Dra. Valeria Mendoza",
      status: "pending",
      reason: null,
      requested_at: "2026-12-01T11:55:00-05:00",
      expires_at: "2026-12-01T12:10:00-05:00",
      decided_by: null,
      decided_at: null,
    };
    const decision = {
      run_id: "run_01",
      turn_id: "turn_01",
      intent: "cancel",
      intent_confidence: 1,
      guardrail: { route: "agent", guardrails: [] },
      verification: { status: "verified" },
      tools: [
        {
          tool: "cancel_appointment",
          decision: "approval",
          rule: "cancel_lt_24h",
          code: "cancel_lt_24h",
          step: 4,
        },
      ],
      steps: { guard: 1, intent: 2, identity: 3, output: 5 },
      risk_score: 10,
      blocked: false,
    };
    const conversation = {
      id: "conv_01ABCDEFGH",
      channel: "simulator",
      external_chat_id: "sim:593990001001",
      display_name: "María Fernanda Ortiz Vera",
      patient_id: "P0001",
      status: "pending_approval",
      verification: { status: "verified", patient_id: "P0001" },
      owner_user_id: null,
      risk_score: 10,
      notice_sent_at: null,
      last_activity_at: "2026-12-01T11:55:00-05:00",
      unread_count: 1,
      open_reminder_id: null,
      scenario_id: null,
      created_at: "2026-12-01T11:54:00-05:00",
      updated_at: "2026-12-01T11:55:00-05:00",
      last_message_preview: "Su solicitud está siendo revisada.",
      phone_match: null,
      patient: { id: "P0001", full_name: "María Fernanda Ortiz Vera" },
    };
    let decided = false;
    mockFetch({
      ...catalog,
      "GET /api/v1/channels/simulator/personas": () =>
        json({
          items: [{ id: "P0001", name: "María Ortiz", phone: "+593 99 000 1001", branch: "URD" }],
        }),
      "GET /api/v1/channels/simulator/scenarios": () => json({ items: [] }),
      "GET /api/v1/channels/simulator/media-presets": () =>
        json({ voice: [], files: [], location: [] }),
      "GET /api/v1/conversations": () =>
        json({ items: decided ? [conversation] : [], next_cursor: null }),
      "GET /api/v1/conversations/conv_01ABCDEFGH/messages": () =>
        json({
          items: decided
            ? [
                {
                  id: "msg_02",
                  conversation_id: conversation.id,
                  direction: "out",
                  sender: "agent",
                  kind: "text",
                  body: "Su cita fue cancelada.",
                  meta: {
                    decision: {
                      ...decision,
                      tools: [{ ...decision.tools[0], decision: "allow" }],
                    },
                  },
                  created_at: "2026-12-01T11:56:00-05:00",
                },
              ]
            : [],
          next_cursor: null,
        }),
      "GET /api/v1/conversations/conv_01ABCDEFGH": () => json(conversation),
      "GET /api/v1/approvals": () => json({ items: decided ? [] : [approval], next_cursor: null }),
      "POST /api/v1/channels/simulator/messages": () =>
        json({
          conversation_id: conversation.id,
          status: "pending_approval",
          duplicate: false,
          trace_id: "run_01",
          decision,
          replies: [
            {
              id: "msg_01",
              text: "Su solicitud está siendo revisada por recepción.",
              quick_replies: [],
              created_at: "2026-12-01T11:55:00-05:00",
            },
          ],
          events: [
            { type: "toolcall", tool: "cancel_appointment", decision: "approval" },
            { type: "message", text: "Su solicitud está siendo revisada por recepción." },
          ],
          approval,
          conversation,
        }),
      "POST /api/v1/approvals/apr_01/approve": () => {
        decided = true;
        return json({ approval: { ...approval, status: "approved" } });
      },
    });
    const user = userEvent.setup();
    renderPage();
    const composer = await screen.findByLabelText("Escriba como paciente…");
    await user.type(composer, "Quiero cancelar mi cita{Enter}");

    expect(await screen.findByText("Cadena de decisión")).toBeInTheDocument();
    expect(screen.getAllByText("Guard de entrada ✓").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Cancelar cita · aprobación/).length).toBeGreaterThan(0);
    expect(screen.getByText("Aprobación pendiente")).toBeInTheDocument();
    expect(screen.getByText("Cancelación con menos de 24 h", { exact: false })).toBeInTheDocument();
    expect(screen.getByTestId("simulator-countdown-ring")).toBeInTheDocument();
    expect(screen.queryByText("Sin eventos todavía.")).not.toBeInTheDocument();
    const shortId = screen.getByTitle("conv_01ABCDEFGH");
    expect(shortId).toHaveAttribute("title", "conv_01ABCDEFGH");

    await user.click(screen.getByRole("button", { name: "Rechazar" }));
    expect(await screen.findByLabelText("Motivo del rechazo")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar rechazo" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    await user.click(screen.getByRole("button", { name: "Aprobar" }));
    await waitFor(() => expect(screen.queryByTestId("simulator-approval")).not.toBeInTheDocument());
    expect(await screen.findByText("Su cita fue cancelada.")).toBeInTheDocument();
  });
});
