import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "./LoginPage";

import { AuthProvider } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";

function response(body: unknown, status: number) {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: "",
    text: async () => JSON.stringify(body),
  } as Response;
}

describe("LoginPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the error banner for invalid credentials", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).includes("/auth/login")) {
          return response(
            {
              error: { code: "invalid_credentials", message: "Usuario o contraseña incorrectos." },
            },
            401,
          );
        }
        return response({ error: { code: "unauthorized", message: "No autenticado" } }, 401);
      }),
    );

    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <LoginPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    await userEvent.type(screen.getByLabelText("Usuario"), "recepcion");
    await userEvent.type(screen.getByLabelText("Contraseña"), "incorrecta");
    await userEvent.click(screen.getByRole("button", { name: "Ingresar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Usuario o contraseña incorrectos.");
    expect(
      screen.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
    ).toBeInTheDocument();
  });
});
