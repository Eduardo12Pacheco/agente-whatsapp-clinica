import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PatientsPage } from "./PatientsPage";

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

const patient = {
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
  appointment_count: 2,
  next_appointment: {
    id: "appt_1",
    patient_id: "P0001",
    patient_name: "María Fernanda Ortiz Vera",
    practitioner_id: "D01",
    practitioner_name: "Dra. Valeria Mendoza",
    branch_code: "URD",
    branch_name: "Urdesa",
    service_code: "LIM",
    service_name: "Limpieza dental (profilaxis)",
    start_at: "2026-12-02T10:00:00-05:00",
    end_at: "2026-12-02T10:45:00-05:00",
    status: "scheduled",
    confirmed_at: null,
    created_via: "simulator",
    created_conversation_id: "conv_01",
  },
};

const detail = {
  patient,
  appointments: [patient.next_appointment],
  conversations: [
    {
      id: "conv_01",
      last_message_preview: "Quiero cancelar mi cita",
      last_activity_at: "2026-12-01T09:10:00-05:00",
      created_at: "2026-12-01T09:00:00-05:00",
    },
  ],
  consent: { lopdp_at: "2026-02-01T10:00:00-05:00", text_version: "2026-11-22" },
};

const clinical = {
  id: "clin_P0001",
  patient_id: "P0001",
  allergies: "Alergia a la penicilina",
  treatment_plan: "Plan: endodoncia pieza 36",
  notes: "Sin observaciones.",
  last_diagnosis: "Caries oclusal",
  updated_at: "2026-11-20T10:00:00-05:00",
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

function renderPage(path = "/pacientes") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/pacientes" element={<PatientsPage />} />
          <Route path="/pacientes/:patientId" element={<PatientsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const list = () => json({ items: [patient], next_cursor: null });

afterEach(() => {
  vi.unstubAllGlobals();
  auth.role = "recepcion";
});

describe("PatientsPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch({ "GET /api/v1/patients": () => new Promise<Response>(() => {}) });
    renderPage();
    expect(screen.getByLabelText("Cargando pacientes")).toBeInTheDocument();
  });

  it("renders the empty state", async () => {
    mockFetch({ "GET /api/v1/patients": () => json({ items: [], next_cursor: null }) });
    renderPage();
    expect(await screen.findByText("Sin pacientes")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch({
      "GET /api/v1/patients": () => json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders rows with the next appointment and sends the search query", async () => {
    const user = userEvent.setup();
    mockFetch({ "GET /api/v1/patients": list });
    renderPage();

    expect(await screen.findByText("María Fernanda Ortiz Vera")).toBeInTheDocument();
    expect(screen.getByText("2800000001")).toBeInTheDocument();
    expect(screen.getByText("2 dic 2026, 10:00")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /María Fernanda Ortiz Vera/ })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Buscar pacientes"), "Ortiz");
    await waitFor(() => {
      const calls = (fetch as unknown as { mock: { calls: [string][] } }).mock.calls;
      expect(calls.some(([url]) => String(url).includes("q=Ortiz"))).toBe(true);
    });
  });

  it("opens the drawer with contact, appointments and consent", async () => {
    mockFetch({
      "GET /api/v1/patients": list,
      "GET /api/v1/patients/P0001": () => json(detail),
      "GET /api/v1/patients/P0001/clinical": () =>
        json({ error: { code: "forbidden", message: "forbidden" } }, 403),
    });
    renderPage("/pacientes/P0001");

    expect(await screen.findByText("Contacto")).toBeInTheDocument();
    expect(screen.getByText("maria@example.com")).toBeInTheDocument();
    expect(screen.getAllByText("Urdesa").length).toBeGreaterThan(0);
    expect(screen.getByText("Otorgado el 1 feb 2026")).toBeInTheDocument();
    expect(screen.getByText("Limpieza dental (profilaxis)")).toBeInTheDocument();
    expect(screen.queryByText("Registro clínico")).not.toBeInTheDocument();
  });

  it("shows the clinical card with the lock banner for clinicians", async () => {
    auth.role = "clinician";
    mockFetch({
      "GET /api/v1/patients": list,
      "GET /api/v1/patients/P0001": () => json(detail),
      "GET /api/v1/patients/P0001/clinical": () => json(clinical),
    });
    renderPage("/pacientes/P0001");

    expect(await screen.findByText("Registro clínico")).toBeInTheDocument();
    expect(
      screen.getByText("Visible solo para clinician. Nunca se envía por canales."),
    ).toBeInTheDocument();
    expect(await screen.findByText("Alergia a la penicilina")).toBeInTheDocument();
  });

  it("requires typing the patient id before the admin erase", async () => {
    auth.role = "admin";
    const user = userEvent.setup();
    mockFetch({
      "GET /api/v1/patients": list,
      "GET /api/v1/patients/P0001": () => json(detail),
    });
    renderPage("/pacientes/P0001");

    await user.click(await screen.findByRole("button", { name: "Más acciones" }));
    await user.click(await screen.findByText("Anonimizar paciente (LOPDP)"));
    const confirm = await screen.findByRole("button", { name: "Anonimizar" });
    expect(confirm).toBeDisabled();

    await user.type(screen.getByLabelText("Escriba el identificador del paciente"), "P0001");
    expect(confirm).toBeEnabled();
  });
});
