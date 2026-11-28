import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TracesPage } from "./TracesPage";

const trace = {
  id: "trc_01",
  conversation_id: "conv_01",
  run_id: "run_01",
  started_at: "2026-12-01T09:05:00-05:00",
  duration_ms: 120,
  status: "ok",
  model: "scripted",
  input_tokens: 30,
  output_tokens: 12,
  steps: [
    {
      node: "ingest",
      started_at: "2026-12-01T09:05:00-05:00",
      duration_ms: 20,
      status: "ok",
      summary: "inbound",
      data: { channel: "simulator" },
    },
    {
      node: "agent",
      started_at: "2026-12-01T09:05:00-05:00",
      duration_ms: 100,
      status: "ok",
      summary: "scripted reply",
      data: { model: "scripted" },
    },
  ],
  policy: { decisions: [{ tool: "verify_identity", decision: "allow", code: null, rule: null }] },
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

function renderPage(path = "/trazas") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/trazas" element={<TracesPage />} />
          <Route path="/trazas/:runId" element={<TracesPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("TracesPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch(() => new Promise<Response>(() => {}));
    renderPage();
    expect(screen.getByLabelText("Cargando trazas")).toBeInTheDocument();
  });

  it("renders an empty state", async () => {
    mockFetch(() => json({ items: [], next_cursor: null }));
    renderPage();
    expect(await screen.findByText("Sin trazas")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch(() => json({ error: { code: "boom", message: "boom" } }, 500));
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("lists runs and opens the timeline with a proportional duration bar", async () => {
    const user = userEvent.setup();
    mockFetch((url) =>
      url.pathname.endsWith("/run_01") ? json(trace) : json({ items: [trace], next_cursor: null }),
    );
    renderPage();

    await user.click((await screen.findAllByTestId("trace-run-link"))[0]!);
    expect(await screen.findByText("Entrada del mensaje")).toBeInTheDocument();
    expect(screen.getByText("Modelo demo · determinista")).toBeInTheDocument();
    expect(screen.getByText("Modelo de lenguaje")).toBeInTheDocument();
    expect(screen.queryByText(/state fields updated/)).not.toBeInTheDocument();
    const bars = screen.getAllByTestId("trace-duration-bar");
    expect(bars[0]).toHaveStyle({ width: "20%" });
    expect(bars[1]).toHaveStyle({ width: "100%" });

    const details = screen.getAllByRole("button", { name: "JSON" });
    expect(screen.queryByText(/"channel"/)).not.toBeInTheDocument();
    await user.click(details[0]!);
    expect(screen.getByText(/"channel"/)).toBeInTheDocument();
  });

  it("never renders a negative duration and uses the shared formatter", async () => {
    mockFetch((url) =>
      url.pathname.endsWith("/run_01")
        ? json({
            ...trace,
            duration_ms: -719_208_178,
            steps: trace.steps.map((step) => ({ ...step, duration_ms: -12 })),
          })
        : json({ items: [trace], next_cursor: null }),
    );
    renderPage("/trazas/run_01");
    expect(await screen.findByText("Entrada del mensaje")).toBeInTheDocument();
    expect(screen.queryByText("-719208178 ms")).not.toBeInTheDocument();
    expect(screen.queryByText("-12 ms")).not.toBeInTheDocument();
    expect(screen.getAllByText("<1 s").length).toBeGreaterThan(0);
  });

  it("shortens conversation and run ids with tooltip and copy (DESIGN §10)", async () => {
    const longConversation = "conv_01M8S5B600S6HBBX9TP2D90NAT";
    const longRun = "run_01M8S5B600S6HBBX9TP2D90NAT";
    const longTrace = {
      ...trace,
      conversation_id: longConversation,
      run_id: longRun,
    };
    mockFetch((url) =>
      url.pathname.endsWith(`/${longRun}`)
        ? json(longTrace)
        : json({ items: [longTrace], next_cursor: null }),
    );
    renderPage(`/trazas/${longRun}`);
    expect(await screen.findByTitle(longConversation)).toHaveTextContent("conv_01M");
    expect(screen.getByTitle(longRun)).toHaveTextContent("run_01M");
    expect(screen.queryByText(longConversation)).not.toBeInTheDocument();
    expect(screen.queryByText(longRun)).not.toBeInTheDocument();
  });

  it("shows policy decisions and avoids rendering raw cédulas", async () => {
    mockFetch((url) =>
      url.pathname.endsWith("/run_01") ? json(trace) : json({ items: [trace], next_cursor: null }),
    );
    renderPage("/trazas/run_01");
    expect(await screen.findByText("Verificar identidad")).toBeInTheDocument();
    expect(screen.getByText("Permitido")).toBeInTheDocument();
    expect(document.body.innerHTML).not.toMatch(/\b28\d{8}\b/);
  });
});
