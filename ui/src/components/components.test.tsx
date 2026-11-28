import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { Avatar } from "./Avatar";
import { Badge, ClassificationBadge, RiskBadge, StatusBadge } from "./Badge";
import { Button } from "./Button";
import { Card, CardHeader } from "./Card";
import { DecisionRibbon } from "./DecisionRibbon";
import { ChatBubble } from "./ChatBubble";
import { Composer } from "./Composer";
import { Dialog } from "./Dialog";
import { Drawer } from "./Drawer";
import { EmptyState } from "./EmptyState";
import { ErrorBanner } from "./ErrorBanner";
import { Inbox } from "./icons";
import { IconButton } from "./IconButton";
import { Logo } from "./Logo";
import { NavRail } from "./NavRail";
import { Skeleton } from "./Skeleton";
import { Switch } from "./Switch";
import { SystemEventLine } from "./SystemEventLine";
import { TBody, TH, THead, TR, Table, TableEmpty } from "./Table";
import { ThemeToggle } from "./ThemeToggle";
import { TraceTimeline } from "./TraceTimeline";
import { Volatile } from "./Volatile";
import { modelPillLabel } from "./TopBar";

import { ThemeProvider } from "@/lib/theme";

describe("Button", () => {
  it("renders every variant and size with data attributes", () => {
    const { rerender } = render(
      <Button variant="primary" size="sm">
        Guardar
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Guardar" });
    expect(button).toHaveAttribute("data-variant", "primary");
    expect(button.className).toContain("h-7");
    rerender(
      <Button variant="danger" size="lg">
        Eliminar
      </Button>,
    );
    expect(screen.getByRole("button", { name: "Eliminar" })).toHaveAttribute(
      "data-variant",
      "danger",
    );
    expect(screen.getByRole("button", { name: "Eliminar" }).className).toContain("h-11");
  });

  it("keeps the label width while loading", () => {
    render(<Button loading>Guardando</Button>);
    const button = screen.getByRole("button", { name: "Guardando" });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toBeDisabled();
    expect(screen.getByTestId("button-spinner")).toBeInTheDocument();
    expect(screen.getByText("Guardando")).toHaveClass("invisible");
  });
});

describe("IconButton", () => {
  it("exposes an aria-label and a tooltip on hover", async () => {
    render(
      <IconButton label="Cerrar panel">
        <Inbox />
      </IconButton>,
    );
    const button = screen.getByRole("button", { name: "Cerrar panel" });
    await userEvent.hover(button);
    await waitFor(() => expect(screen.getByRole("tooltip")).toHaveTextContent("Cerrar panel"));
  });
});

describe("Badge", () => {
  it("maps fixed status meanings", () => {
    render(
      <>
        <StatusBadge status="bot" />
        <StatusBadge status="pending_approval" />
        <StatusBadge status="locked" />
      </>,
    );
    expect(screen.getByText("Agente")).toBeInTheDocument();
    expect(screen.getByText("Aprobación")).toBeInTheDocument();
    expect(screen.getByText("Bloqueado")).toBeInTheDocument();
  });

  it("marks P3/P4 with a lock and risk levels with tones", () => {
    render(
      <>
        <ClassificationBadge level="P3" />
        <RiskBadge risk="high" />
        <Badge tone="success">Correcto</Badge>
      </>,
    );
    expect(screen.getByText("P3 Clínico")).toBeInTheDocument();
    expect(screen.getByText("P3 Clínico").querySelector("svg")).not.toBeNull();
    expect(screen.getByText("Riesgo alto")).toHaveAttribute("data-tone", "danger");
    expect(screen.getByText("Correcto")).toHaveAttribute("data-tone", "success");
  });
});

describe("Table", () => {
  it("renders a sticky header and an empty state inside the frame", () => {
    render(
      <Table aria-label="Pacientes">
        <THead>
          <TR>
            <TH>Nombre</TH>
            <TH numeric>Citas</TH>
          </TR>
        </THead>
        <TBody>
          <TableEmpty colSpan={2} />
        </TBody>
      </Table>,
    );
    expect(document.querySelector("thead")?.className).toContain("sticky");
    expect(screen.getByText("Nombre")).toBeInTheDocument();
    expect(screen.getByText("No hay resultados.")).toBeInTheDocument();
  });
});

describe("Drawer and Dialog", () => {
  it("traps focus and closes the drawer on Escape", async () => {
    const onOpenChange = vi.fn();
    render(
      <Drawer open onOpenChange={onOpenChange} title="Detalle">
        Contenido
      </Drawer>,
    );
    const drawer = await screen.findByRole("dialog");
    await waitFor(() => expect(drawer.contains(document.activeElement)).toBe(true));
    await userEvent.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("traps focus inside the dialog", async () => {
    render(
      <Dialog
        open
        onOpenChange={() => {}}
        title="Confirmar"
        footer={<button type="button">Aceptar</button>}
      >
        Texto
      </Dialog>,
    );
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
  });
});

describe("Composer", () => {
  it("sends on Enter and inserts a newline on Shift+Enter", async () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} />);
    const input = screen.getByRole("textbox");
    await userEvent.type(input, "Hola");
    await userEvent.keyboard("{Enter}");
    expect(onSend).toHaveBeenCalledWith("Hola");
    onSend.mockClear();
    await userEvent.type(input, "Linea uno");
    await userEvent.keyboard("{Shift>}{Enter}{/Shift}");
    await userEvent.type(input, "Linea dos");
    await userEvent.keyboard("{Enter}");
    expect(onSend).toHaveBeenCalledWith("Linea uno\nLinea dos");
  });
});

describe("ChatBubble and system events", () => {
  it("renders the three variants with captions", () => {
    render(
      <>
        <ChatBubble variant="patient" time="09:00">
          Hola
        </ChatBubble>
        <ChatBubble variant="agent" time="09:01">
          Bienvenido
        </ChatBubble>
        <ChatBubble variant="operator" author="Ana" time="09:02">
          Le ayudo
        </ChatBubble>
      </>,
    );
    expect(screen.getByText("Agente")).toBeInTheDocument();
    expect(screen.getByText("Ana")).toBeInTheDocument();
    expect(screen.getAllByText(/09:0/)).toHaveLength(3);
  });

  it("expands system event details", async () => {
    render(<SystemEventLine label="Herramienta ejecutada" details={<code>args</code>} />);
    expect(screen.queryByText("args")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Ver detalles/ }));
    expect(screen.getByText("args")).toBeInTheDocument();
  });
});

describe("states", () => {
  it("renders skeleton, empty and error states", () => {
    render(
      <>
        <Skeleton lines={2} />
        <EmptyState icon={Inbox} title="Sin conversaciones" />
        <ErrorBanner message="Falló" onRetry={() => {}} />
      </>,
    );
    expect(screen.getByRole("status", { name: "Cargando contenido" })).toBeInTheDocument();
    expect(screen.getByText("Sin conversaciones")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Falló");
  });

  it("marks volatile values for screenshot masking", () => {
    render(<Volatile>09:00</Volatile>);
    expect(screen.getByText("09:00")).toHaveAttribute("data-volatile", "true");
  });
});

function NavHarness() {
  const [expanded, setExpanded] = useState(false);
  return (
    <MemoryRouter initialEntries={["/bandeja"]}>
      <Routes>
        <Route
          path="/bandeja"
          element={
            <NavRail
              expanded={expanded}
              onToggle={() => setExpanded((value) => !value)}
              counts={{ approvals: 2 }}
            />
          }
        />
      </Routes>
    </MemoryRouter>
  );
}

describe("suite shell", () => {
  it("renders the canonical inline leaf logo", () => {
    render(<Logo />);
    const logo = screen.getByRole("img", { name: "Logotipo de Clínica Dental Ceibo" });
    expect(logo.tagName.toLowerCase()).toBe("svg");
    expect(logo.querySelector('path[fill="var(--accent)"]')).not.toBeNull();
  });

  it("labels the model pill without raw provider ids", () => {
    expect(modelPillLabel({ ok: true, provider: "fake", model: "free" })).toBe(
      "Modelo demo · determinista",
    );
    expect(modelPillLabel({ ok: true, provider: "ollama", model: "qwen2.5:7b-instruct" })).toBe(
      "Ollama · qwen2.5:7b-instruct",
    );
    expect(modelPillLabel({ ok: false })).toBe("Modelo no disponible");
  });
});

describe("NavRail", () => {
  it("marks the active route and expands on toggle", async () => {
    render(<NavHarness />);
    const inbox = screen.getByRole("link", { name: "Bandeja" });
    expect(inbox).toHaveAttribute("aria-current", "page");
    expect(screen.getByTestId("nav-active-bar")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Navegación principal" });
    expect(nav).toHaveAttribute("data-expanded", "false");
    await userEvent.click(screen.getByRole("button", { name: "Expandir menú" }));
    expect(nav).toHaveAttribute("data-expanded", "true");
    expect(screen.getByText("Bandeja")).toBeInTheDocument();
  });
});

describe("ThemeToggle", () => {
  it("persists the chosen theme", async () => {
    window.localStorage.clear();
    document.documentElement.setAttribute("data-theme", "light");
    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );
    await userEvent.click(screen.getByTestId("theme-toggle"));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(window.localStorage.getItem("clinic-theme")).toBe("dark");
    await userEvent.click(screen.getByTestId("theme-toggle"));
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });
});

describe("Card, Switch, Avatar and TraceTimeline", () => {
  it("renders card headers with at most one action", () => {
    render(
      <Card>
        <CardHeader title="Modelo" action={<button type="button">Probar</button>} />
      </Card>,
    );
    expect(screen.getByRole("heading", { name: "Modelo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Probar" })).toBeInTheDocument();
  });

  it("toggles the switch", async () => {
    render(<Switch label="Recordatorios" />);
    const control = screen.getByRole("switch", { name: "Recordatorios" });
    await userEvent.click(control);
    expect(control).toHaveAttribute("data-state", "checked");
  });

  it("renders initials and a trace timeline with duration bars", () => {
    render(
      <>
        <Avatar name="María Fernanda Ortiz" />
        <TraceTimeline
          steps={[
            { node: "ingest", status: "ok", durationMs: 10, data: { turn: 1 } },
            { node: "agent", status: "error", durationMs: 40, summary: "timeout" },
          ]}
        />
      </>,
    );
    expect(screen.getByText("MF")).toBeInTheDocument();
    expect(screen.getByText("Entrada del mensaje")).toBeInTheDocument();
    expect(screen.getByText(/Mensaje recibido \(texto\)/)).toBeInTheDocument();
    expect(screen.getAllByText("<1 s").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /JSON/ })).toBeInTheDocument();
  });
});

describe("DecisionRibbon", () => {
  const decision = {
    run_id: "run_01",
    turn_id: "turn_01",
    intent: "cancel",
    intent_confidence: 0.92,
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
    steps: { guard: 1, intent: 2, identity: 3, output: 6 },
    risk_score: 10,
    blocked: false,
  };

  it("renders the chain with Spanish labels and trace deep links", () => {
    render(
      <MemoryRouter>
        <DecisionRibbon decision={decision} />
      </MemoryRouter>,
    );
    expect(screen.getAllByText("Guard de entrada ✓").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Intención «Cancelación»/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/92,0\s%/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Identidad ✓/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Cancelar cita · aprobación/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Guard de salida ✓").length).toBeGreaterThan(0);
    const links = screen.getAllByRole("link");
    expect(links.some((link) => link.getAttribute("href") === "/trazas/run_01#paso-4")).toBe(true);
  });

  it("labels deterministic intents without inventing a percentage", () => {
    render(
      <MemoryRouter>
        <DecisionRibbon
          decision={{
            ...decision,
            intent_confidence: null,
            guardrail: { route: "forced", guardrails: [] },
          }}
        />
      </MemoryRouter>,
    );
    expect(document.body.textContent).not.toMatch(/%/);
    const chip = screen
      .getAllByText(/Intención «Cancelación»/)
      .find((element) => element.textContent?.includes("regla"));
    expect(chip).toBeDefined();
  });

  it("omits the percentage for a plain answer with no measured confidence", () => {
    render(
      <MemoryRouter>
        <DecisionRibbon decision={{ ...decision, intent_confidence: null }} />
      </MemoryRouter>,
    );
    expect(document.body.textContent).not.toMatch(/%/);
    const chip = screen
      .getAllByText(/Intención «Cancelación»/)
      .find((element) => element.textContent?.includes("sin medida"));
    expect(chip).toBeDefined();
  });

  it("shows blocking guardrails and blocked output in danger tone", () => {
    render(
      <MemoryRouter>
        <DecisionRibbon
          decision={{
            ...decision,
            guardrail: { route: "canned", guardrails: ["injection"] },
            blocked: true,
          }}
        />
      </MemoryRouter>,
    );
    expect(screen.getAllByText("Guard de entrada ✗").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Guard de salida ✗").length).toBeGreaterThan(0);
  });
});
