# Política de seguridad

## Alcance

Este repositorio implementa un asistente para una clínica **ficticia** con datos **sintéticos**. No
debe desplegarse con datos de pacientes reales ni con números de WhatsApp reales en la variante no
oficial del canal.

## Cómo reportar una vulnerabilidad

No abra un issue público para vulnerabilidades. Use el reporte privado de seguridad de GitHub
("Security" → "Report a vulnerability") o contacte al mantenedor del repositorio. Incluya:

- versión afectada (salida de `clinic-wa version`);
- pasos mínimos para reproducir el problema;
- impacto esperado (por ejemplo, fuga de datos clasificados P1–P4, omisión del control de políticas,
  ejecución de herramientas sin autorización);
- cualquier prueba de concepto sin datos reales.

No incluya secretos, claves de API ni datos personales en el reporte.

## Controles relevantes

- Clasificación de datos P0–P4 aplicada en el esquema y en los resultados de herramientas.
- Verificación de identidad con bloqueo por intentos fallidos.
- Puerta de políticas que autoriza cada herramienta; el modelo no puede ejecutar herramientas
  directamente.
- Filtro de salida y redacción de PII en logs, trazas y errores.
- Auditoría encadenada por hash.
- Canales enlazados solo a `127.0.0.1` por defecto y firmados con HMAC cuando corresponde.

## Versiones soportadas

Solo la última versión publicada recibe correcciones de seguridad. Al ser un proyecto de portafolio,
no se garantiza soporte a largo plazo.

## Accepted advisories

Dependabot/npm advisories that cannot be fixed without violating a binding pin are
recorded here (plan amendment A2). The security job gates the sidecar at
`--audit-level=critical` and the UI at `--audit-level=high`.

### WhatsApp sidecar (`sidecar/`)

`whatsapp-web.js@1.34.8` transitively pins `puppeteer@24.38.0` and its browser
download helpers. `npm run audit:prod` reports 16 advisories (11 high, 5 moderate,
0 critical) under the browser-download chain only: GHSA-jmr9-qjv8-65gv,
GHSA-7pqw-9j4j-h8q3 (extract-zip), GHSA-c475-qrg2-pj4r, GHSA-5pm8-86m8-9m6r,
GHSA-r4jh-29pc-gfqr (basic-ftp), GHSA-mrhx-c7xc-m3w5 (zod), plus transitive
`puppeteer`/`puppeteer-core`/`@puppeteer/browsers`/`chromium-bidi` entries. The
only proposed fix downgrades `whatsapp-web.js` to 1.34.2, which contradicts
decision D21. The runtime path is skipped with `PUPPETEER_SKIP_DOWNLOAD=1` (system
Chromium in Docker), and the public npm advisory list has no patched release in
this chain. Re-evaluate when upstream publishes a fixed release.

### Operator console (`ui/`)

`pnpm --dir ui audit --prod --audit-level high` reports no known vulnerabilities
(2026-11-23).
