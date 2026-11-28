import { describe, expect, it } from "vitest";

import {
  auditEventLabel,
  clinicBranchName,
  clinicPractitionerName,
  clinicServiceName,
  denyCodeLabel,
  traceModelLabel,
} from "./labels";

describe("auditEventLabel", () => {
  it("maps machine event keys to Spanish labels", () => {
    expect(auditEventLabel("message.outbound")).toBe("Mensaje enviado");
    expect(auditEventLabel("policy.tool_allowed")).toBe("Herramienta permitida");
    expect(auditEventLabel("approval.requested")).toBe("Aprobación solicitada");
    expect(auditEventLabel("channel.webjs.link_requested")).toBe("Vínculo de WhatsApp solicitado");
  });

  it("falls back to a generic Spanish label for unknown keys", () => {
    expect(auditEventLabel("something.unknown")).toBe("Evento del sistema");
  });
});

describe("denyCodeLabel", () => {
  it("maps deny codes to Spanish labels", () => {
    expect(denyCodeLabel("not_verified")).toBe("Identidad no verificada");
    expect(denyCodeLabel("forbidden_arg")).toBe("Argumento no permitido");
    expect(denyCodeLabel("new_code")).toBe("Solicitud no permitida");
  });
});

describe("traceModelLabel", () => {
  it("never shows the fake provider or its script ids", () => {
    expect(traceModelLabel("free")).toBe("Modelo demo · determinista");
    expect(traceModelLabel("scripted")).toBe("Modelo demo · determinista");
    expect(traceModelLabel("demo_booking")).toBe("Modelo demo · determinista");
  });

  it("keeps a real model name as a secondary, human-readable label", () => {
    expect(traceModelLabel("qwen2.5:7b-instruct")).toBe("Modelo: qwen2.5:7b-instruct");
    expect(traceModelLabel("")).toBe("Modelo no disponible");
  });
});

describe("clinic catalog labels", () => {
  const branches = [{ code: "URD", name: "Urdesa" }];
  const services = [{ code: "LIM", name: "Limpieza dental (profilaxis)" }];
  const practitioners = [{ id: "D01", name: "Dra. Valeria Mendoza" }];

  it("resolves branch, service and practitioner names", () => {
    expect(clinicBranchName("URD", branches)).toBe("Urdesa");
    expect(clinicServiceName("LIM", services)).toBe("Limpieza dental (profilaxis)");
    expect(clinicPractitionerName("D01", practitioners)).toBe("Dra. Valeria Mendoza");
  });

  it("returns null for unknown codes so callers can fall back to the code", () => {
    expect(clinicBranchName("XXX", branches)).toBeNull();
    expect(clinicServiceName("XXX", services)).toBeNull();
    expect(clinicPractitionerName("XXX", practitioners)).toBeNull();
  });
});
