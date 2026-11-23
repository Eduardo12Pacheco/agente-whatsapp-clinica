# ADR-0005: Estrategia de empaquetado y distribución

## Estado

Aceptada (2026-11-23). Implementada en T21 (spec de PyInstaller, smoke del bundle e instaladores);
la publicación de artefactos en el Release queda para T22/T24.

**Pendiente (external):** el host de ejecución es Linux y GitHub Actions está bloqueado por el
límite de facturación de la cuenta, así que T21 solo construye y prueba el bundle `linux-x64` y el
instalador POSIX. Los bundles `windows-x64` y `macos-arm64` se construirán y smoke-testearán en la
matriz de CI (T22); `install.ps1` se validó aquí con PowerShell 7 en Linux (parseo, `-Check` y ciclo
instalar/desinstalar contra activos `file://`), no ejecutando `clinic-wa.exe`.

## Context

El contrato de distribución exige que el producto se use de cinco formas: SDK, CLI, REST + SSE, UI
web servida por el mismo proceso y binarios/instaladores. El propietario pidió explícitamente
"instaladores para todos los sistemas operativos" y un producto que se sienta terminado, no solo un
repositorio de Python. El objetivo de esta ronda no incluye publicar en PyPI ni mantener un servicio
en la nube: todo debe funcionar localmente, sin cuentas ni claves.

Restricciones relevantes:

- Python 3.12, `src/` layout, `uv` con `uv.lock`; el paquete debe instalarse también con
  `uv tool install <wheel-url>`.
- La UI React se compila a `src/clinic_whatsapp_agent/web/static/` y el proceso FastAPI la sirve.
- El canal no oficial `whatsapp-web.js` vive en un sidecar Node separado; requiere Node, Chromium y
  una sesión persistente, por lo que no encaja dentro de un binario Python.
- La extra `[voice]` arrastra FFmpeg (vía `av`) y modelos grandes; no es necesaria para el producto
  base y aumentaría mucho el tamaño del bundle.
- Los binarios deben construirse en una matriz de CI para `windows-x64`, `linux-x64` y
  `macos-arm64`, y cada uno debe poder probarse sin red.
- Un build desde el sdist no incluye por sí solo la UI compilada ni las fuentes del sidecar: el
  wheel que se construye desde el sdist saldría incompleto si no se declaran como artefactos.

## Decision

1. **PyInstaller 6.22.3, modo `onedir`, un binario por plataforma.** El spec vive en
   `packaging/pyinstaller/clinic-wa.spec`, el punto de entrada en
   `packaging/pyinstaller/entry.py` (llama a `multiprocessing.freeze_support()` y al mismo Typer
   `app`). El directorio resultante `clinic-wa/` contiene `clinic-wa` (o `clinic-wa.exe`) y
   `_internal/`.
2. **Todo lo que el producto necesita viaja dentro del bundle.** `collect_data_files` del paquete
   incluye `sample_data/` (hechos, KB, PDFs, scripts, personas), migraciones Alembic, locale y
   `web/static/`. Se añaden `sqlite_vec` (datos + biblioteca dinámica; si el Python del sistema no
   permite cargarla, el índice usa el fallback puro en Python) y `tzdata` en Windows. Se copian los
   metadatos de las distribuciones que el código consulta en tiempo de importación y se declaran
   los `hiddenimports` de LangGraph/LangChain/Uvicorn/argon2 que el análisis estático no ve.
3. **La UI se compila antes del bundle.** El target `make bundle` ejecuta `pnpm --dir ui build`,
   sincroniza el grupo `build` con la extra `openai` y llama a PyInstaller. El smoke
   (`scripts/smoke_bundle.py`) verifica `version`, `doctor --offline` (con estado de `sqlite-vec`),
   `seed` + `chat --model fake --script`, y un `serve --demo --fake` que responde health y sirve el
   `index.html` de React. Cualquier paso falla con salida no cero.
4. **El wheel contiene las fuentes del sidecar; el sdist contiene además la UI compilada.** Se usa
   `uv build --sdist --wheel` (nunca `uv build` a secas, porque el wheel se construiría desde un
   sdist incompleto). El wheel mapea `sidecar/src`, `package.json` y `package-lock.json` a
   `clinic_whatsapp_agent/sidecar_src/` mediante `force-include`; el sdist declara los mismos
   archivos y la UI como `artifacts`. Nunca se incluyen `node_modules/` ni los tests del sidecar.
   El bundle PyInstaller copia además las fuentes del sidecar en `_internal/sidecar/`, que es donde
   `clinic-wa whatsapp link` las busca cuando corre congelado; también las deja en la raíz del
   bundle para comodidad del operador.
5. **La voz y el sidecar Node no entran en el binario.** La extra `[voice]` (FFmpeg dentro de `av`,
   modelos grandes) y el árbol npm del sidecar quedan fuera de los bundles y se documentan como
   límites conocidos. El comando `whatsapp link` funciona desde un bundle cuando el usuario tiene
   Node ≥ 22.12, porque las fuentes se copian y el comando ejecuta `npm ci --omit=dev`.
6. **Instaladores `install.sh` e `install.ps1`.** Detectan plataforma/arquitectura, descargan el
   archivo del Release (`CLINIC_INSTALL_BASE_URL` permite `file://` en pruebas), verifican el
   SHA-256 contra `SHA256SUMS`, instalan en un directorio de usuario, crean un launcher
   (`~/.local/bin/clinic-wa` o `clinic-wa.cmd`) y son idempotentes. `--check`/`-Check` solo
   comprueban prerequisitos; `--uninstall`/`-Uninstall` eliminan bundle y launcher y **conservan**
   el directorio de datos (`CLINIC_HOME`).
7. **Contingencia pre-aprobada (D30).** Si tras tres intentos documentados el bundle no arranca por
   una incompatibilidad de PyInstaller con LangGraph/sqlite-vec/tiktoken, se permite quitar la extra
   `[openai]` del bundle y/o confiar en el fallback de sqlite-vec, registrando los tres intentos en
   el Log. No fue necesario aplicarla: el bundle Linux se construyó y pasó el smoke.

## Consequences

- Positivo: un único `clinic-wa serve` entrega API, SSE y UI; el usuario no necesita Python ni Node
  para el producto base.
- Positivo: el mismo árbol de código produce wheel, sdist y binarios, y los tests de contenido
  detectan regresiones (UI o fuentes del sidecar ausentes) antes de publicar.
- Positivo: los instaladores son verificables sin red usando `file://`, lo que permite probar el
  flujo de checksum, idempotencia y desinstalación en CI y en local.
- Costo: el bundle `onedir` pesa cientos de MB (LangChain/LangGraph y dependencias); se acepta a
  cambio de arranque rápido y de no requerir un entorno virtual.
- Costo: Windows y macOS solo se validan realmente en la matriz de CI (T22); en Linux se probó el
  bundle local y el instalador POSIX. `install.ps1` se valida en Linux con PowerShell 7 mediante
  parseo y un ciclo instalar/desinstalar con activos `file://`, y en Windows en CI.
- Riesgo aceptado: la biblioteca `whatsapp-web.js` sigue fuera del binario y puede requerir Chromium
  del sistema; el canal no oficial mantiene su advertencia de Términos de Servicio.

## Alternatives considered

- **`--onefile`**: arranque lento (descomprime en cada ejecución), difícil de inspeccionar y peor
  para un producto que sirve una UI; se descartó por D30.
- **Solo wheel + `uv tool install`**: sencillo y ya soportado, pero no cumple el requisito de
  binarios/instaladores para tres sistemas operativos ni el "producto instalable" que pidió el
  propietario.
- **Incluir la extra `[voice]` y el sidecar con Chromium dentro del binario**: multiplica el tamaño,
  añade FFmpeg GPL y obliga a empaquetar un navegador; se descartó y se documentó como límite.
- **Nuitka o cx_Freeze**: viables, pero PyInstaller es la opción fijada por D30 y la que tiene
  hooks verificados para las dependencias usadas.
- **Construir el wheel directamente desde el árbol sin sdist**: es lo que hace `uv build` por
  defecto, pero rompe la reproducibilidad del sdist; se prohíbe en el plan y en este ADR.
