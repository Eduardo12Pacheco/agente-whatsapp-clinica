import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { webjsRiskText } from "@/i18n/es-EC";

import { SettingsPage } from "./SettingsPage";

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

const settings = {
  model: {
    provider: "fake",
    chat_model: "scripted",
    embed_provider: "fake",
    embed_model: "fake-hash-256-v1",
    ollama_url: "http://127.0.0.1:11500",
    openai_model: "gpt-6-luna",
    openai_key_configured: false,
    status: { ok: true, provider: "fake", model: "scripted" },
  },
  channels: {
    simulator: { enabled: true, state: "ready" },
    webjs: { enabled: true, state: "enabled" },
  },
  clock: { mode: "demo", now: "2026-12-01T09:00:00-05:00" },
  demo: true,
  data: { configured: true, name: "clinic" },
  about: { version: "0.1.0.dev0", python: "3.12", data_dir: "clinic" },
};

const policy = {
  tools: [
    {
      name: "search_knowledge",
      purpose: "Buscar en la base pública",
      requires_verified: false,
      risk: "low",
      risk_es: "bajo",
      approval_rule: null,
      system_only: false,
      max_result_class: "P0",
      rate_limited: false,
    },
  ],
  approval_rules: [{ rule: "cancel_lt_24h", description: "Cancelar requiere aprobación." }],
  classification: [
    { level: "P0", name: "Público", examples: "horarios", rule: "Cualquiera puede verlo." },
  ],
};

const channel = {
  enabled: true,
  state: "stopped",
  qr_data_url: null,
  qr_updated_at: null,
  me: null,
  since: null,
  reconnect_attempts: 0,
  sidecar_reachable: true,
};

function json(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: "",
    text: async () => JSON.stringify(body),
  } as Response;
}

type Handler = (url: URL, init?: RequestInit) => Response | Promise<Response>;

function mockFetch(handlers: Record<string, Handler>, fallback?: Handler) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const method = (init?.method ?? "GET").toUpperCase();
      const handler = handlers[`${method} ${url.pathname}`] ?? fallback;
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
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const baseHandlers = (): Record<string, Handler> => ({
  "GET /api/v1/settings": () => json({ ...settings, model: { ...settings.model } }),
  "GET /api/v1/users": () =>
    json({
      items: [
        {
          id: "u1",
          username: "admin",
          role: "admin",
          disabled: false,
          created_at: "2026-01-01T00:00:00Z",
        },
      ],
      next_cursor: null,
    }),
  "GET /api/v1/policy": () => json(policy),
  "GET /api/v1/clock": () => json({ mode: "demo", now: "2026-12-01T09:00:00-05:00" }),
  "GET /api/v1/channels/webjs/status": () => json(channel),
  "GET /api/v1/health": () => json({ status: "ok", version: "0.1.0.dev0" }),
});

afterEach(() => {
  vi.unstubAllGlobals();
  auth.role = "admin";
});

describe("SettingsPage states", () => {
  it("renders a skeleton while loading the admin settings", () => {
    mockFetch({
      "GET /api/v1/settings": () => new Promise<Response>(() => {}),
      "GET /api/v1/clock": () => json({ mode: "demo", now: "2026-12-01T09:00:00-05:00" }),
      "GET /api/v1/policy": () => json(policy),
    });
    renderPage();
    expect(screen.getByLabelText("Cargando ajustes")).toBeInTheDocument();
  });

  it("shows human provider labels and a Spanish demo status instead of raw ids", async () => {
    mockFetch({
      ...baseHandlers(),
      "GET /api/v1/settings": () =>
        json({
          ...settings,
          model: {
            ...settings.model,
            status: { ok: true, provider: "fake", detail: "deterministic scripted model" },
          },
        }),
    });
    renderPage();
    expect(await screen.findByText("Modelo de chat")).toBeInTheDocument();
    expect(screen.getAllByText("Modelo demo").length).toBe(2);
    expect(screen.queryByText("fake")).not.toBeInTheDocument();
    expect(screen.queryByText("deterministic scripted model")).not.toBeInTheDocument();
    expect(screen.getByText("Modelo demo determinista, sin conexión externa.")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch({
      ...baseHandlers(),
      "GET /api/v1/settings": () => json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders the admin cards and tests the model connection", async () => {
    const user = userEvent.setup();
    mockFetch({
      ...baseHandlers(),
      "POST /api/v1/settings/model/test": () => json({ ok: true, latency_ms: 5, detail: null }),
    });
    renderPage();
    expect(await screen.findByText("Modelo")).toBeInTheDocument();
    expect(screen.getByText("Canales")).toBeInTheDocument();
    expect(screen.getByText("Políticas")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Probar conexión" }));
    expect(await screen.findByText("Conexión correcta (5 ms).")).toBeInTheDocument();
  });

  it("saves the OpenAI key write-only and shows Clave configurada", async () => {
    const user = userEvent.setup();
    let configured = false;
    mockFetch({
      ...baseHandlers(),
      "PUT /api/v1/settings/openai-key": () => {
        configured = true;
        return json({ configured: true });
      },
      "GET /api/v1/settings": () =>
        json({ ...settings, model: { ...settings.model, openai_key_configured: configured } }),
    });
    renderPage();
    const input = await screen.findByLabelText("Clave de OpenAI");
    await user.type(input, "sk-test-secret-1234");
    await user.click(screen.getByRole("button", { name: "Guardar clave" }));
    expect(await screen.findByText("Clave configurada")).toBeInTheDocument();
    await waitFor(() => expect(input).toHaveValue(""));
  });

  it("requires the risk checkbox before linking and then shows the QR", async () => {
    const user = userEvent.setup();
    let linked = false;
    mockFetch({
      ...baseHandlers(),
      "POST /api/v1/channels/webjs/link": () => {
        linked = true;
        return json({ state: "starting" });
      },
      "GET /api/v1/channels/webjs/status": () =>
        json(
          linked
            ? {
                ...channel,
                state: "qr",
                qr_data_url:
                  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
              }
            : channel,
        ),
    });
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Vincular WhatsApp" }));
    expect(await screen.findByText(webjsRiskText)).toBeInTheDocument();
    const continueButton = screen.getByRole("button", { name: "Continuar" });
    expect(continueButton).toBeDisabled();
    await user.click(
      screen.getByRole("checkbox", {
        name: /Entiendo que mi número puede ser bloqueado/,
      }),
    );
    expect(continueButton).toBeEnabled();
    await user.click(continueButton);
    await waitFor(() =>
      expect(screen.getByRole("img", { name: "Escanee el código QR" })).toBeInTheDocument(),
    );
  });

  it("shows restricted states to non-admins without calling the admin APIs", async () => {
    auth.role = "recepcion";
    const calls: string[] = [];
    mockFetch(
      {
        "GET /api/v1/policy": () => json(policy),
        "GET /api/v1/clock": () => json({ mode: "demo", now: "2026-12-01T09:00:00-05:00" }),
        "GET /api/v1/health": () => json({ status: "ok", version: "0.1.0.dev0" }),
      },
      (url) => {
        calls.push(url.pathname);
        return json({ items: [], next_cursor: null });
      },
    );
    renderPage();
    expect((await screen.findAllByText("Solo administradores")).length).toBe(4);
    expect(calls).not.toContain("/api/v1/settings");
    expect(calls).not.toContain("/api/v1/users");
  });

  it("advances the demo clock by 24 hours", async () => {
    const user = userEvent.setup();
    let minutes = 0;
    mockFetch({
      ...baseHandlers(),
      "POST /api/v1/clock/advance": (_url, init) => {
        const body = JSON.parse(String(init?.body)) as { minutes: number };
        minutes = body.minutes;
        return json({ mode: "demo", now: "2026-12-02T09:00:00-05:00" });
      },
    });
    renderPage();
    await user.click(await screen.findByRole("button", { name: "+24 horas" }));
    await waitFor(() => expect(minutes).toBe(1440));
  });
});
