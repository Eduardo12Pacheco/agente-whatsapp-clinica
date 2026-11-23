import { createBrowserRouter, Navigate } from "react-router";

import { AppShell } from "@/components/AppShell";

import { LoginPage } from "@/features/auth/LoginPage";
import { AgendaPage } from "@/features/agenda/AgendaPage";
import { AuditPage } from "@/features/audit/AuditPage";
import { ApprovalsPage } from "@/features/approvals/ApprovalsPage";
import { InboxPage } from "@/features/inbox/InboxPage";
import { PatientsPage } from "@/features/patients/PatientsPage";
import { SimulatorPage } from "@/features/simulator/SimulatorPage";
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
      { path: "bandeja", element: <InboxPage /> },
      { path: "bandeja/:conversationId", element: <InboxPage /> },
      { path: "simulador", element: <SimulatorPage /> },
      { path: "aprobaciones", element: <ApprovalsPage /> },
      { path: "pacientes", element: <PatientsPage /> },
      { path: "pacientes/:patientId", element: <PatientsPage /> },
      { path: "agenda", element: <AgendaPage /> },
      { path: "auditoria", element: <AuditPage /> },
      { path: "trazas", element: <PlaceholderPage titleKey="pages.trazas.title" /> },
      { path: "trazas/:runId", element: <PlaceholderPage titleKey="pages.trazas.title" /> },
      { path: "evaluacion", element: <PlaceholderPage titleKey="pages.evaluacion.title" /> },
      { path: "ajustes", element: <PlaceholderPage titleKey="pages.ajustes.title" /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export const router = createBrowserRouter(routes);
