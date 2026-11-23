import { createBrowserRouter, Navigate } from "react-router";

import { AppShell } from "@/components/AppShell";

import { LoginPage } from "@/features/auth/LoginPage";
import { RequireAuth } from "@/features/auth/RequireAuth";
import { NotFoundPage } from "@/features/_placeholder/NotFoundPage";
import { PlaceholderPage } from "@/features/_placeholder/PlaceholderPage";

export const routes = [
  { path: "/login", element: <LoginPage /> },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Navigate to="/bandeja" replace /> },
      { path: "bandeja", element: <PlaceholderPage titleKey="pages.bandeja.title" /> },
      {
        path: "bandeja/:conversationId",
        element: <PlaceholderPage titleKey="pages.bandeja.title" />,
      },
      { path: "simulador", element: <PlaceholderPage titleKey="pages.simulador.title" /> },
      { path: "aprobaciones", element: <PlaceholderPage titleKey="pages.aprobaciones.title" /> },
      { path: "pacientes", element: <PlaceholderPage titleKey="pages.pacientes.title" /> },
      {
        path: "pacientes/:patientId",
        element: <PlaceholderPage titleKey="pages.pacientes.title" />,
      },
      { path: "agenda", element: <PlaceholderPage titleKey="pages.agenda.title" /> },
      { path: "auditoria", element: <PlaceholderPage titleKey="pages.auditoria.title" /> },
      { path: "trazas", element: <PlaceholderPage titleKey="pages.trazas.title" /> },
      { path: "trazas/:runId", element: <PlaceholderPage titleKey="pages.trazas.title" /> },
      { path: "evaluacion", element: <PlaceholderPage titleKey="pages.evaluacion.title" /> },
      { path: "ajustes", element: <PlaceholderPage titleKey="pages.ajustes.title" /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export const router = createBrowserRouter(routes);
