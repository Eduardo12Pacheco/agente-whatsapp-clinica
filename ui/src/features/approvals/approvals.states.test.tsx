import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApprovalsPage } from "./ApprovalsPage";
import type { ApprovalPayload } from "./queries";

const approval: ApprovalPayload = {
  id: "appr_01",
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

const conversation = {
  id: "conv_01",
  channel: "simulator",
  external_chat_id: "sim:593990001001",
  display_name: "María Fernanda Ortiz Vera",
  patient_id: "P0001",
  status: "pending_approval",
  verification: { status: "verified", patient_id: "P0001" },
  owner_user_id: null,
  risk_score: 0,
  notice_sent_at: null,
  last_activity_at: "2026-12-01T11:55:00-05:00",
  unread_count: 1,
  open_reminder_id: null,
  scenario_id: null,
  created_at: "2026-12-01T11:54:00-05:00",
  updated_at: "2026-12-01T11:55:00-05:00",
  last_message_preview: "Quiero cancelar mi cita",
  phone_match: null,
  patient: { id: "P0001", full_name: "María Fernanda Ortiz Vera" },
  ticket: null,
  appointments: [],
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
        <ApprovalsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const clock = () => json({ mode: "frozen", now: "2026-12-01T12:00:00-05:00" });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ApprovalsPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () => new Promise<Response>(() => {}),
    });
    renderPage();
    expect(screen.getAllByLabelText("Cargando aprobaciones").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });

  it("renders the empty state", async () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () => json({ items: [], next_cursor: null }),
    });
    renderPage();
    expect(await screen.findByText("No hay aprobaciones pendientes.")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () => json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders a pending card with risk, description, rule and countdown", async () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () => json({ items: [approval], next_cursor: null }),
      "GET /api/v1/conversations/conv_01": () => json(conversation),
    });
    renderPage();

    expect(await screen.findByText("Riesgo alto")).toBeInTheDocument();
    expect(screen.getByText(approval.description)).toBeInTheDocument();
    expect(
      screen.getByText("Regla: Cancelación con menos de 24 h"),
    ).toBeInTheDocument();
    expect(screen.getByText("cancel_lt_24h")).toBeInTheDocument();
    expect(screen.getByTestId("approval-countdown-ring")).toBeInTheDocument();
    expect(screen.getAllByText(/^\d{2}:\d{2}$/)).toHaveLength(1);
    expect(screen.queryByText(/Vence en/)).not.toBeInTheDocument();
    expect(screen.getByText("María Fernanda Ortiz Vera")).toBeInTheDocument();
    expect(await screen.findByText("10:00")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aprobar" })).toBeInTheDocument();
  });

  it("requires a non-empty reason before confirming a rejection", async () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () => json({ items: [approval], next_cursor: null }),
      "GET /api/v1/conversations/conv_01": () => json(conversation),
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: "Rechazar" }));
    const confirm = screen.getByRole("button", { name: "Confirmar rechazo" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo"), "El paciente no lo solicitó.");
    await waitFor(() => expect(confirm).toBeEnabled());
  });

  it("shows the resolved history in a table", async () => {
    mockFetch({
      "GET /api/v1/clock": clock,
      "GET /api/v1/approvals": () =>
        json({
          items: [
            {
              ...approval,
              status: "approved",
              decided_by: "u1",
              decided_at: "2026-12-01T12:01:00-05:00",
            },
          ],
          next_cursor: null,
        }),
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Resueltas" }));
    expect(await screen.findByText("Aprobada")).toBeInTheDocument();
    expect(screen.getByText("u1")).toBeInTheDocument();
  });
});
