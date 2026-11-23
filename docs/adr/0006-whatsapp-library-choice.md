# ADR-0006: Elección de la librería no oficial de WhatsApp

## Estado

Aceptada (2026-11-22). El adaptador está implementado detrás del sidecar Node (T15).

## Context

El propietario pidió un adaptador real de WhatsApp de tipo no oficial. Las dos opciones maduras son
`whatsapp-web.js` y `@whiskeysockets/baileys`. La elección afecta a la estabilidad, al consumo de
recursos, al riesgo de bloqueo y al esfuerzo de mantenimiento. Ambos incumplen los Términos de
Servicio de WhatsApp, que prohíben la automatización no autorizada y el acceso por medios
automatizados; el riesgo es suspensión o bloqueo permanente del número.

Datos verificados el 2026-11-22:

| | `whatsapp-web.js` | `@whiskeysockets/baileys` |
|---|---|---|
| Última versión | 1.34.8 (2026-11-12), estable | 7.0.0-rc14, aún release candidate |
| Licencia | Apache-2.0 | MIT |
| Enfoque | cliente real de WhatsApp Web en Chromium vía Puppeteer | reimplementación del protocolo multidispositivo, sin navegador |
| Sesión | `LocalAuth` persistente | credenciales propias, ESM |
| Costo | ~170 MB de Chromium y 300–500 MB de RAM | más ligero |

## Decision

Se usa **`whatsapp-web.js` 1.34.8 exacto**, dentro de un sidecar Node aislado (`sidecar/`), con
`takeoverOnConflict: false`, `LocalAuth` en `<data>/whatsapp/session`, reconexión con backoff
exponencial y jitter (1 s → 60 s), y un único archivo (`wa-adapter.js`) que importa la librería. El
resto del sidecar trabaja contra una interfaz `WaClient`, de modo que cambiar a Baileys o a la Cloud
API solo afecte a ese adaptador.

El canal es opcional, está desactivado por defecto (`CLINIC_WEBJS_ENABLED=false`), no se incluye en
los bundles PyInstaller y exige una confirmación explícita del riesgo de Términos de Servicio antes de
vincular un número.

## Consequences

- Positivo: API estable y semver, tipos de mensaje completos, sesión persistente y menos riesgo de
  ruptura por cambios de protocolo que una release candidate.
- Costo: Chromium aumenta el tamaño y la RAM; se acepta porque el canal es opcional y no participa en
  los tests de CI, que usan un cliente simulado.
- Costo: la librería es no oficial y puede dejar de funcionar cuando WhatsApp cambie la web; el
  adaptador aislado limita el impacto y el usuario puede volver al simulador.
- Riesgo aceptado: el número usado puede ser bloqueado. La documentación, el diálogo de la UI y el
  comando `clinic-wa whatsapp link` lo advierten; la aceptación se audita.

## Alternatives considered

- **Baileys 7.0.0-rc14**: más ligero y sin navegador, pero es una release candidate, ESM-only y
  reimplementa el protocolo, justo lo que WhatsApp persigue con más agresividad.
- **Cloud API oficial**: es la opción recomendada para producción, pero exige cuenta de empresa,
  número dedicado y plantillas aprobadas; no está disponible para esta demostración.
- **No implementar canal real**: elimina el riesgo, pero incumple el objetivo del propietario de
  demostrar una integración real detrás de un flag.
