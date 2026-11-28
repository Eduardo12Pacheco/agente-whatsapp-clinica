import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AgentTab } from "./AgentTab";
import { ConversationList } from "./ConversationList";
import { ConversationPane } from "./ConversationPane";
import { countByFilter } from "./filters";
import { PatientTab } from "./PatientTab";
import type { ConversationDetail, ConversationSummary } from "./queries";
import { TicketTab } from "./TicketTab";

const conversation: ConversationDetail = {
  id: "conv_01",
  channel: "simulator",
  external_chat_id: "sim:593990001001",
  display_name: "María Fernanda Ortiz Vera",
  patient_id: "P0001",
  status: "bot",
  verification: { status: "verified", patient_id: "P0001" },
  owner_user_id: null,
  risk_score: 0,
  notice_sent_at: null,
  last_activity_at: "2026-12-01T09:10:00-05:00",
  unread_count: 1,
  open_reminder_id: null,
  scenario_id: null,
  created_at: "2026-12-01T09:00:00-05:00",
  updated_at: "2026-12-01T09:10:00-05:00",
  last_message_preview: "Hola, quiero una limpieza",
  phone_match: { patient_id: "P0001", matches: true },
  patient: {
    id: "P0001",
    full_name: "María Fernanda Ortiz Vera",
    cedula: "2800000001",
    birth_date: "1988-03-12",
    sex: "F",
    phone: "+593 99 000 1001",
    email: "maria@example.com",
    preferred_branch: "URD",
    preferred_branch_name: "Urdesa",
    insurer: "Seguros Andinos Demo",
    guardian_name: null,
    guardian_cedula: null,
    consent_lopdp_at: "2026-02-01T10:00:00-05:00",
    reminder_opt_in: true,
    has_referral: false,
  },
  ticket: null,
  appointments: [],
};

const counts = countByFilter([conversation]);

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

function renderWithQuery(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ConversationList states", () => {
  const base = {
    items: [],
    counts,
    activeId: null,
    activeIndex: -1,
    query: "",
    filter: "all" as const,
    onQueryChange: () => {},
    onFilterChange: () => {},
    onRetry: () => {},
    onSelect: () => {},
  };

  it("renders a layout-matching skeleton while loading", () => {
    renderWithQuery(<ConversationList {...base} loading error={false} />);
    expect(screen.getByLabelText("Cargando conversaciones")).toBeInTheDocument();
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });

  it("renders the empty state when there are no conversations", () => {
    renderWithQuery(<ConversationList {...base} loading={false} error={false} />);
    expect(screen.getByText("Sin conversaciones")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    const onRetry = vi.fn();
    renderWithQuery(<ConversationList {...base} loading={false} error onRetry={onRetry} />);
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalled();
  });

  it("uses a chat glyph for the channel, not a phone outline", () => {
    renderWithQuery(
      <ConversationList
        {...base}
        items={[conversation as unknown as ConversationSummary]}
        counts={countByFilter([conversation as unknown as ConversationSummary])}
        loading={false}
        error={false}
      />,
    );

    const channel = screen.getByLabelText("Simulador");
    expect(channel).toHaveAttribute("data-channel-glyph", "chat");
    expect(channel.getAttribute("class") ?? "").toContain("lucide-message-square-text");
  });
});

describe("ConversationPane states", () => {
  it("renders a messages skeleton while loading", () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/messages": () => new Promise<Response>(() => {}),
      "GET /api/v1/conversations/conv_01/agent-context": () => new Promise<Response>(() => {}),
      "POST /api/v1/conversations/conv_01/read": () => json({}, 204),
    });
    renderWithQuery(
      <ConversationPane conversation={conversation} role="recepcion" currentUserId={null} />,
    );
    expect(screen.getAllByLabelText("Cargando mensajes").length).toBeGreaterThan(0);
  });

  it("shows only the short conversation id with tooltip and copy (DESIGN §10)", async () => {
    const longId = "conv_01M8S5B600S6HBBX9TP2D90NAT";
    mockFetch({
      [`GET /api/v1/conversations/${longId}/messages`]: () =>
        json({ items: [], next_cursor: null }),
      [`GET /api/v1/conversations/${longId}/agent-context`]: () =>
        json({ conversation_id: longId, tool_calls: [], policy_decisions: [] }),
      [`POST /api/v1/conversations/${longId}/read`]: () => json({}, 204),
    });
    renderWithQuery(
      <ConversationPane
        conversation={{ ...conversation, id: longId }}
        role="recepcion"
        currentUserId={null}
      />,
    );
    const short = await screen.findByTitle(longId);
    expect(short).toHaveTextContent("conv_01M");
    expect(screen.queryByText(longId)).not.toBeInTheDocument();
  });

  it("renders the empty conversation state", async () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/messages": () => json({ items: [], next_cursor: null }),
      "GET /api/v1/conversations/conv_01/agent-context": () =>
        json({
          conversation_id: "conv_01",
          intent: null,
          retrieval: null,
          tool_calls: [],
          policy_decisions: [],
          risk_score: 0,
          verification: {},
          last_run_id: null,
          trace: null,
        }),
      "POST /api/v1/conversations/conv_01/read": () => json({}, 204),
    });
    renderWithQuery(
      <ConversationPane conversation={conversation} role="recepcion" currentUserId={null} />,
    );
    expect(await screen.findByText("Aún no hay mensajes.")).toBeInTheDocument();
  });

  it("renders an inline error banner with retry", async () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/messages": () =>
        json({ error: { code: "boom", message: "boom" } }, 500),
      "GET /api/v1/conversations/conv_01/agent-context": () => json({ tool_calls: [] }),
      "POST /api/v1/conversations/conv_01/read": () => json({}, 204),
    });
    renderWithQuery(
      <ConversationPane conversation={conversation} role="recepcion" currentUserId={null} />,
    );
    expect(await screen.findByText("No se pudieron cargar los mensajes.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders the decision ribbon under each agent reply with trace links", async () => {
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
          step: 3,
        },
      ],
      steps: { guard: 1, intent: 2, identity: 4, output: 5 },
      risk_score: 0,
      blocked: false,
    };
    mockFetch({
      "GET /api/v1/conversations/conv_01/messages": () =>
        json({
          items: [
            {
              id: "msg_in",
              conversation_id: "conv_01",
              direction: "in",
              sender: "patient",
              kind: "text",
              body: "Quiero cancelar mi cita",
              meta: {},
              created_at: "2026-12-01T09:05:00-05:00",
            },
            {
              id: "msg_out",
              conversation_id: "conv_01",
              direction: "out",
              sender: "agent",
              kind: "text",
              body: "Su solicitud está siendo revisada por recepción.",
              meta: { decision },
              created_at: "2026-12-01T09:05:01-05:00",
            },
          ],
          next_cursor: null,
        }),
      "GET /api/v1/conversations/conv_01/agent-context": () => json({ tool_calls: [] }),
      "POST /api/v1/conversations/conv_01/read": () => json({}, 204),
    });
    renderWithQuery(
      <ConversationPane conversation={conversation} role="recepcion" currentUserId={null} />,
    );
    expect((await screen.findAllByText("Guard de entrada ✓")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Identidad ✓/).length).toBeGreaterThan(0);
    const links = screen.getAllByRole("link");
    expect(links.some((link) => link.getAttribute("href") === "/trazas/run_01#paso-3")).toBe(true);
  });

  it("opens the conversation anchored at the latest message", async () => {
    const scrollTopValues = new Map<Element, number>();
    const originalScrollHeight = Object.getOwnPropertyDescriptor(Element.prototype, "scrollHeight");
    const originalClientHeight = Object.getOwnPropertyDescriptor(Element.prototype, "clientHeight");
    const originalScrollTop = Object.getOwnPropertyDescriptor(Element.prototype, "scrollTop");
    Object.defineProperty(Element.prototype, "scrollHeight", {
      configurable: true,
      get: () => 1_200,
    });
    Object.defineProperty(Element.prototype, "clientHeight", {
      configurable: true,
      get: () => 400,
    });
    Element.prototype.scrollIntoView = vi.fn();
    Object.defineProperty(Element.prototype, "scrollTop", {
      configurable: true,
      get(this: Element) {
        return scrollTopValues.get(this) ?? 0;
      },
      set(this: Element, value: number) {
        scrollTopValues.set(this, value);
      },
    });
    mockFetch({
      "GET /api/v1/conversations/conv_01/messages": () =>
        json({
          items: Array.from({ length: 12 }, (_, index) => ({
            id: `msg_${index}`,
            conversation_id: "conv_01",
            direction: "in",
            sender: "patient",
            kind: "text",
            body: `Mensaje ${index}`,
            meta: {},
            created_at: "2026-12-01T09:10:00-05:00",
          })),
          next_cursor: null,
        }),
      "GET /api/v1/conversations/conv_01/agent-context": () => json({ tool_calls: [] }),
      "POST /api/v1/conversations/conv_01/read": () => json({}, 204),
    });

    try {
      renderWithQuery(
        <ConversationPane conversation={conversation} role="recepcion" currentUserId={null} />,
      );
      await screen.findByText("Mensaje 11");
      const scroll = await screen.findByTestId("conversation-scroll");
      expect(scroll.scrollTop).toBe(1_200);
    } finally {
      if (originalScrollHeight) {
        Object.defineProperty(Element.prototype, "scrollHeight", originalScrollHeight);
      }
      if (originalClientHeight) {
        Object.defineProperty(Element.prototype, "clientHeight", originalClientHeight);
      }
      if (originalScrollTop) {
        Object.defineProperty(Element.prototype, "scrollTop", originalScrollTop);
      } else {
        delete (Element.prototype as { scrollTop?: number }).scrollTop;
      }
    }
  });
});

describe("context tab states", () => {
  it("PatientTab shows the P3 skeleton for a clinician", () => {
    mockFetch({
      "GET /api/v1/patients/P0001/clinical": () => new Promise<Response>(() => {}),
    });
    renderWithQuery(<PatientTab conversation={conversation} role="clinician" />);
    expect(screen.getByText("Registro clínico")).toBeInTheDocument();
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });

  it("PatientTab shows the empty state without a patient", () => {
    renderWithQuery(
      <PatientTab conversation={{ ...conversation, patient: null }} role="recepcion" />,
    );
    expect(screen.getByText("No registrado")).toBeInTheDocument();
  });

  it("PatientTab confirms verification instead of the contradictory phone hint", () => {
    renderWithQuery(<PatientTab conversation={conversation} role="recepcion" />);
    expect(screen.getByText("Urdesa")).toBeInTheDocument();
    expect(screen.getByText("12 mar 1988")).toBeInTheDocument();
    expect(
      screen.getByText("Identidad verificada (cédula + fecha de nacimiento)"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Coincide con el teléfono registrado/)).not.toBeInTheDocument();
  });

  it("PatientTab keeps the phone-match hint only while unverified", () => {
    renderWithQuery(
      <PatientTab
        conversation={{
          ...conversation,
          verification: { status: "anonymous", patient_id: null },
        }}
        role="recepcion"
      />,
    );
    expect(
      screen.getByText("Coincide con el teléfono registrado de P0001 (no verificado)"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Identidad verificada/)).not.toBeInTheDocument();
  });

  it("AgentTab shows a skeleton while the context loads", () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/agent-context": () => new Promise<Response>(() => {}),
    });
    renderWithQuery(<AgentTab conversation={conversation} enabled />);
    expect(screen.getAllByTestId("skeleton").length).toBeGreaterThan(0);
  });

  it("AgentTab shows the empty state when the turn has no activity", async () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/agent-context": () =>
        json({
          conversation_id: "conv_01",
          intent: null,
          retrieval: null,
          tool_calls: [],
          policy_decisions: [],
          risk_score: 0,
          verification: {},
          last_run_id: null,
          trace: null,
        }),
    });
    renderWithQuery(<AgentTab conversation={conversation} enabled />);
    expect(await screen.findByTestId("agent-empty")).toBeInTheDocument();
  });

  it("AgentTab shows an error banner with retry", async () => {
    mockFetch({
      "GET /api/v1/conversations/conv_01/agent-context": () =>
        json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderWithQuery(<AgentTab conversation={conversation} enabled />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("TicketTab shows the no-ticket state", () => {
    renderWithQuery(<TicketTab conversation={conversation} />);
    expect(screen.getByText("No hay ticket abierto.")).toBeInTheDocument();
  });

  it("TicketTab marks an emergency ticket as urgent", () => {
    const emergency: ConversationDetail = {
      ...conversation,
      status: "human",
      ticket: {
        id: "tkt_01",
        conversation_id: "conv_01",
        reason: "emergency",
        priority: "urgent",
        summary: "Emergencia reportada por el paciente. Requiere atención humana urgente.",
        status: "open",
        created_at: "2026-12-01T09:10:00-05:00",
        taken_by: null,
        closed_at: null,
      },
    };
    renderWithQuery(<TicketTab conversation={emergency} />);
    expect(screen.getByText("Urgente")).toBeInTheDocument();
    expect(screen.getByText("emergency")).toBeInTheDocument();
    expect(screen.getByText(/Requiere atención humana urgente/)).toBeInTheDocument();
  });
});
