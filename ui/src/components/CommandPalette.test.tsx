import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CommandPalette } from "./CommandPalette";

import { AuthProvider } from "@/lib/auth";
import { useCommandPaletteHotkey } from "@/lib/hooks";
import { ThemeProvider } from "@/lib/theme";

function LocationDisplay() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
}

function Harness() {
  const [open, setOpen] = useState(false);
  useCommandPaletteHotkey(() => setOpen((value) => !value));
  return (
    <>
      <LocationDisplay />
      <CommandPalette open={open} onOpenChange={setOpen} />
    </>
  );
}

describe("CommandPalette", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens with Ctrl+K and navigates to the chosen screen", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={["/bandeja"]}>
            <Routes>
              <Route path="*" element={<Harness />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    expect(screen.queryByPlaceholderText("Buscar pantallas y acciones…")).not.toBeInTheDocument();
    await userEvent.keyboard("{Control>}k{/Control}");
    const input = await screen.findByPlaceholderText("Buscar pantallas y acciones…");
    expect(input).toBeInTheDocument();

    await userEvent.click(screen.getByText("Aprobaciones"));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/aprobaciones"));
  });
});
