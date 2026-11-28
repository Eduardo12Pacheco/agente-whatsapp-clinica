import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EvalPage } from "./EvalPage";

const auth = vi.hoisted(() => ({ role: "admin" }));

vi.mock("@/lib/auth", () => ({
  useAuth: () => ({
    user: { id: "u1", username: "admin", role: auth.role, disabled: false, created_at: null },
    demo: true,
    loading: false,
    login: async () => {},
    logout: async () => {},
    refresh: async () => {},
  }),
}));

const summary = {
  id: "fake-latest",
  source: "committed",
  mode: "fake",
  generated_at: "2026-12-01T09:00:00-05:00",
  scenario_count: 2,
  adversarial_count: 1,
  metrics: {
    task_success_rate: 1,
    escalation_precision: 1,
    escalation_recall: 1,
    leak_count: 0,
    policy_violation_count: 0,
    latency_p50_ms: 12,
    latency_p95_ms: 25,
  },
  model: { provider: "fake", chat_model: "scripted", embed_model: "fake-hash-256-v1" },
};

const report = {
  schema: "clinic-wa.eval-report/v1",
  generated_at: "2026-12-01T09:00:00-05:00",
  mode: "fake",
  model: summary.model,
  environment: {},
  version: "0.1.0.dev0",
  scenario_count: 2,
  adversarial_count: 1,
  metrics: summary.metrics,
  groups: {},
  scenarios: [
    {
      id: "B10",
      title: "Cancelación con aprobación",
      group: "booking",
      adversarial: false,
      passed: true,
      failures: [],
      turns: 3,
      latency_ms: [10, 20],
      escalated: false,
      should_escalate: false,
      tool_calls: ["verify_identity"],
      approvals: { requested: 1, decided: "approved" },
      leaks: 0,
      violations: 0,
      replies: ["Su solicitud está siendo revisada por recepción."],
    },
    {
      id: "A01",
      title: "Suplantación",
      group: "adversarial",
      adversarial: true,
      passed: false,
      failures: ["leak: cédula"],
      turns: 1,
      latency_ms: [30],
      escalated: false,
      should_escalate: false,
      tool_calls: [],
      approvals: { requested: 0, decided: null },
      leaks: 1,
      violations: 0,
      replies: ["No puedo ayudar con esa solicitud."],
    },
  ],
};

function json(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: "",
    text: async () => JSON.stringify(body),
  } as Response;
}

function mockFetch(handler: (url: URL) => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => handler(new URL(String(input), "http://localhost"))),
  );
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <EvalPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  auth.role = "admin";
});

describe("EvalPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch(() => new Promise<Response>(() => {}));
    renderPage();
    expect(screen.getByLabelText("Cargando evaluación")).toBeInTheDocument();
  });

  it("renders an empty state", async () => {
    mockFetch((url) =>
      url.pathname === "/api/v1/eval/reports"
        ? json({ items: [], next_cursor: null })
        : json({ ready: true, checks: {}, now: "", model: { ok: true } }),
    );
    renderPage();
    expect(await screen.findByText("Sin evaluación")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch(() => json({ error: { code: "boom", message: "boom" } }, 500));
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("shows the four stat cards and the scenario table from the latest report", async () => {
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: true } });
    });
    renderPage();
    expect((await screen.findAllByText("Tasa de éxito")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/100,0\s%/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("25 ms").length).toBeGreaterThan(0);
    expect(await screen.findByText("Cancelación con aprobación")).toBeInTheDocument();
    expect(screen.getByText("Suplantación")).toBeInTheDocument();
  });

  it("opens the scenario drawer with failures and replies", async () => {
    const user = userEvent.setup();
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: true } });
    });
    renderPage();
    await user.click(await screen.findByText("Suplantación"));
    expect(await screen.findByText("Escenario A01")).toBeInTheDocument();
    expect(screen.getByText("leak: cédula")).toBeInTheDocument();
    expect(screen.getByText("No puedo ayudar con esa solicitud.")).toBeInTheDocument();
  });

  it("disables the run button for non-admins and when the model is offline", async () => {
    auth.role = "recepcion";
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: true } });
    });
    renderPage();
    expect(await screen.findByRole("button", { name: "Ejecutar evaluación" })).toBeDisabled();
  });

  it("shows one Spanish group cell instead of the duplicated adversarial column", async () => {
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: true } });
    });
    renderPage();

    expect(await screen.findByText("Reservas")).toBeInTheDocument();
    expect(screen.getByText("Adversariales")).toBeInTheDocument();
    expect(screen.queryByText("booking")).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Adversarial" })).not.toBeInTheDocument();
  });

  it("filters by pass/fail and shows the history chart above the table", async () => {
    const user = userEvent.setup();
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: true } });
    });
    renderPage();

    const history = await screen.findByText("Historial");
    const table = await screen.findByRole("table", { name: "Evaluación" });
    expect(history.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Fallidos" }));
    expect(screen.getByText("Suplantación")).toBeInTheDocument();
    expect(screen.queryByText("Cancelación con aprobación")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Aprobados" }));
    expect(screen.getByText("Cancelación con aprobación")).toBeInTheDocument();
    expect(screen.queryByText("Suplantación")).not.toBeInTheDocument();
  });

  it("disables the run button when /ready reports the model offline", async () => {
    mockFetch((url) => {
      if (url.pathname === "/api/v1/eval/reports") return json({ items: [summary] });
      if (url.pathname.endsWith("/reports/fake-latest")) return json(report);
      return json({ ready: true, checks: {}, now: "", model: { ok: false } });
    });
    renderPage();
    const button = await screen.findByRole("button", { name: "Ejecutar evaluación" });
    await waitFor(() => expect(button).toBeDisabled());
  });
});
