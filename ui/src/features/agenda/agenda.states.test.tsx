import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AgendaPage } from "./AgendaPage";

// Radix Select needs the pointer-capture API that jsdom does not implement.
if (!Element.prototype.hasPointerCapture) {
  Element.prototype.hasPointerCapture = () => false;
  Element.prototype.releasePointerCapture = () => {};
  Element.prototype.scrollIntoView = () => {};
}

const appointment = {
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
};

function daysFor(weekStart: string, holidays: string[] = []) {
  const start = new Date(`${weekStart}T12:00:00Z`);
  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(start);
    date.setUTCDate(date.getUTCDate() + index);
    const iso = date.toISOString().slice(0, 10);
    const weekday = (date.getUTCDay() + 6) % 7;
    return {
      date: iso,
      weekday,
      holiday: holidays.includes(iso),
      open: weekday < 6,
      hours: weekday < 5 ? "08:00-19:00" : weekday === 5 ? "08:00-13:00" : null,
    };
  });
}

const working = [
  ...[0, 1, 2, 3, 4].map((weekday) => ({
    practitioner_id: "D01",
    weekday,
    branch: "URD",
  })),
  ...[1, 3, 5].map((weekday) => ({
    practitioner_id: "D03",
    weekday,
    branch: "SAM",
  })),
];

const clinic = {
  clinic: {
    name: "Clínica Dental Ceibo",
    short_name: "Ceibo Dental",
    city: "Guayaquil",
    timezone: "America/Guayaquil",
    currency: "USD",
  },
  branches: [
    { code: "URD", name: "Urdesa", address: "Av. Ficticia 101" },
    { code: "SAM", name: "Samborondón", address: "Km 1.5 Vía Ficticia" },
  ],
  practitioners: [
    {
      id: "D01",
      name: "Dra. Valeria Mendoza",
      specialty: "Odontología general",
      schedule: { "0": "URD", "1": "URD", "2": "URD", "3": "URD", "4": "URD" },
    },
    {
      id: "D03",
      name: "Dra. Camila Rivas",
      specialty: "Ortodoncia",
      schedule: { "1": "SAM", "3": "SAM", "5": "SAM" },
    },
  ],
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

function renderPage(path = "/agenda") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AgendaPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const baseHandlers = (agendaBody: unknown): Record<string, Handler> => ({
  "GET /api/v1/clock": () => json({ mode: "frozen", now: "2026-12-01T09:00:00-05:00" }),
  "GET /api/v1/clinic": () => json(clinic),
  "GET /api/v1/agenda": () => json(agendaBody),
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("AgendaPage states", () => {
  it("renders a skeleton while loading", () => {
    mockFetch({
      ...baseHandlers({}),
      "GET /api/v1/agenda": () => new Promise<Response>(() => {}),
    });
    renderPage();
    expect(screen.getByLabelText("Cargando agenda")).toBeInTheDocument();
  });

  it("renders an error banner with retry", async () => {
    mockFetch({
      ...baseHandlers({}),
      "GET /api/v1/agenda": () => json({ error: { code: "boom", message: "boom" } }, 500),
    });
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("renders the empty-week banner with an action", async () => {
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [],
        holidays: [],
        working,
      }),
    );
    renderPage();
    expect(await screen.findByText("Sin citas esta semana")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ir a hoy" })).toBeInTheDocument();
  });

  it("positions the 10:00 block at 144 px and opens the drawer", async () => {
    const user = userEvent.setup();
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [appointment],
        holidays: [],
        working,
      }),
    );
    renderPage();

    const block = await screen.findByRole("button", {
      name: /Limpieza dental \(profilaxis\) · María Fernanda Ortiz Vera.*10:00–10:45.*Programada/,
    });
    expect(block).toHaveStyle({ top: "144px" });

    await user.click(block);
    expect(await screen.findByText("appt_1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir conversación" })).toHaveAttribute(
      "href",
      "/bandeja/conv_01",
    );
    expect(screen.queryByText("Confirmada")).not.toBeInTheDocument();
  });

  it("greys non-working weekdays when the practitioner changes", async () => {
    const user = userEvent.setup();
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [],
        holidays: [],
        working,
      }),
    );
    renderPage();

    await user.click(await screen.findByLabelText("Profesional"));
    await user.click(await screen.findByRole("option", { name: /D03/ }));

    await waitFor(() => {
      expect(screen.getByTestId("closed-2026-11-30")).toBeInTheDocument();
      expect(screen.getByTestId("closed-2026-12-02")).toBeInTheDocument();
      expect(screen.getByTestId("closed-2026-12-04")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("closed-2026-12-01")).not.toBeInTheDocument();
    expect(screen.queryByTestId("closed-2026-12-03")).not.toBeInTheDocument();
  });

  it("drops the status badge in short blocks but keeps it in tall ones", async () => {
    const longAppointment = {
      ...appointment,
      id: "appt_long",
      service_code: "END",
      service_name: "Endodoncia unirradicular",
      start_at: "2026-12-02T11:00:00-05:00",
      end_at: "2026-12-02T12:30:00-05:00",
    };
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [appointment, longAppointment],
        holidays: [],
        working,
      }),
    );
    renderPage();

    const shortBlock = await screen.findByRole("button", {
      name: /Limpieza dental \(profilaxis\) · María Fernanda Ortiz Vera.*Programada/,
    });
    expect(shortBlock.querySelector("[data-tone]")).toBeNull();
    expect(shortBlock).toHaveAttribute("title", expect.stringContaining("Programada"));
    expect(shortBlock.className).not.toContain("border-l-4");

    const tallBlock = screen.getByRole("button", {
      name: /Endodoncia unirradicular · María Fernanda Ortiz Vera.*Programada/,
    });
    expect(within(tallBlock).getByText("Programada")).toBeInTheDocument();
  });

  it("keeps the Saturday header on two lines without repeating the full date", async () => {
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [],
        holidays: [],
        working,
      }),
    );
    renderPage();

    const header = await screen.findByTestId("day-header-2026-12-05");
    expect(header).toHaveTextContent("sáb 5 dic");
    expect(header).not.toHaveTextContent("2026");
    expect(header.children.length).toBeLessThanOrEqual(2);
  });

  it("offers a Todas option in the branch filter", async () => {
    const user = userEvent.setup();
    mockFetch(
      baseHandlers({
        week_start: "2026-11-30",
        week_end: "2026-12-06",
        days: daysFor("2026-11-30"),
        appointments: [],
        holidays: [],
        working,
      }),
    );
    renderPage();

    expect(await screen.findByLabelText("Sede")).toHaveTextContent("Todas");
    await user.click(await screen.findByLabelText("Sede"));
    expect(await screen.findByRole("option", { name: "Todas" })).toBeInTheDocument();
  });

  it("marks a holiday week with the holiday badge", async () => {
    mockFetch(
      baseHandlers({
        week_start: "2026-12-21",
        week_end: "2026-12-27",
        days: daysFor("2026-12-21", ["2026-12-25"]),
        appointments: [],
        holidays: ["2026-12-25"],
        working,
      }),
    );
    renderPage("/agenda?week=2026-12-21");
    expect(await screen.findByText("Feriado")).toBeInTheDocument();
  });
});
