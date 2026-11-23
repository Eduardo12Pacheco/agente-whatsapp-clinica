# Empaquetado y distribución

El producto se distribuye de cinco formas con el mismo núcleo: **SDK** de Python, **CLI** `clinic-wa`,
**API REST + SSE** servida por FastAPI, **UI React** servida por el mismo proceso y **bundles /
instaladores** para sistemas de escritorio. Esta guía cubre la quinta; las decisiones completas están
en [ADR-0005](adr/0005-packaging-strategy.md).

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Artefactos de un release `v*`

| Artefacto | Contenido | Plataforma |
|---|---|---|
| `clinic_whatsapp_agent-*.whl` | paquete Python, UI compilada y fuentes del sidecar | cualquiera con Python 3.12–3.13 |
| `clinic_whatsapp_agent-*.tar.gz` | sdist con UI, sidecar y migraciones | build reproducible |
| `clinic-wa-<versión>-linux-x64.tar.gz` | PyInstaller onedir + UI | Linux x86_64 |
| `clinic-wa-<versión>-macos-arm64.tar.gz` | PyInstaller onedir + UI | macOS Apple Silicon |
| `clinic-wa-<versión>-windows-x64.zip` | PyInstaller onedir + UI | Windows x86_64 |
| `agente-whatsapp-clinica-compose-<versión>.zip` | Compose, Dockerfile, wheel y sidecar | Docker local |
| `install.sh`, `install.ps1`, `SHA256SUMS` | instaladores y checksums | Linux/macOS, Windows |

El workflow `release.yml` construye la UI, el wheel y el sdist, la matriz de bundles (cada uno
smoke-testeado en su runner), los instaladores y el bundle Compose, y crea el Release con
`GITHUB_TOKEN` y `gh release create`. **Nunca** se publica una imagen en un registry: Compose compila
localmente desde los archivos incluidos, así que el release no necesita credenciales extra.

## Instalación rápida

### 1. Instalador (Linux/macOS o Windows)

```bash
curl -fsSL https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/latest/download/install.sh | bash
```

```powershell
irm https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/latest/download/install.ps1 | iex
```

Los instaladores detectan OS/arquitectura, descargan el bundle que corresponde, verifican su SHA-256
contra `SHA256SUMS`, instalan en `${XDG_DATA_HOME:-$HOME/.local/share}/clinic-wa` (Windows:
`%LOCALAPPDATA%\clinic-wa`) y crean un lanzador (`~/.local/bin/clinic-wa` o `clinic-wa.cmd`).
Soportan `--check`/`-Check` (solo requisitos), `--uninstall`/`-Uninstall` (borra bundle y lanzador,
conserva `CLINIC_HOME`), reejecución idempotente y las variables `CLINIC_INSTALL_VERSION`,
`CLINIC_INSTALL_BASE_URL` y `CLINIC_INSTALL_DIR`. El flujo completo se prueba contra activos locales
`file://` para no depender de la red.

### 2. `uv tool install` desde el wheel del release

```bash
uv tool install --from https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/download/v0.1.0/clinic_whatsapp_agent-0.1.0-py3-none-any.whl clinic-whatsapp-agent
```

Sustituya la URL por la versión publicada. El wheel lleva la UI compilada; `clinic-wa serve` sirve la
consola completa.

### 3. Docker Compose

```bash
unzip agente-whatsapp-clinica-compose-0.1.0.zip && cd agente-whatsapp-clinica-compose && ./compose-init.sh
docker compose up -d app
```

El bundle arranca `app` en `127.0.0.1:21000`, Ollama en `127.0.0.1:21001` (con un one-shot que
descarga `qwen2.5:7b-instruct` y `bge-m3`) y, con `--profile whatsapp`, el sidecar en
`127.0.0.1:21010`. `compose-init.sh` genera `.env` con secretos aleatorios y la contraseña inicial de
`admin` (se imprime una vez). Todos los bindings son loopback.

## Bundles PyInstaller

- **Modo onedir** (no onefile): arranque más rápido y librerías visibles para el smoke test.
- Spec: `packaging/pyinstaller/clinic-wa.spec`; entrada: `packaging/pyinstaller/entry.py`.
- Incluye `web/static` (UI), `sample_data` (KB, PDFs, scripts), `locale`, migraciones Alembic como
  datos, `sqlite-vec` (datos + librería dinámica), `tzdata`, metadatos de importación y el sidecar en
  `_internal/sidecar` y en la raíz del bundle.
- Excluye `faster_whisper`, `ctranslate2`, `av`, `onnxruntime`, `tkinter`, `pytest`, `hypothesis`,
  `mypy`, `ruff` y el `node_modules` del sidecar.
- Smoke local: `uv run python scripts/smoke_bundle.py dist-bundle/clinic-wa` ejecuta `version`,
  `doctor --offline`, `seed`, `chat --model fake` y `serve` + health + `index.html`.

Comandos de construcción local (Linux):

```bash
pnpm --dir ui build
uv build --sdist --wheel
uv sync --group build --extra openai
uv run pyinstaller packaging/pyinstaller/clinic-wa.spec --noconfirm --distpath dist-bundle --workpath build/pyi
uv run python scripts/smoke_bundle.py dist-bundle/clinic-wa
```

## Qué queda fuera y por qué

| Excluido | Motivo |
|---|---|
| Extra `[voice]` (faster-whisper, FFmpeg vía `av`) | tamaño y licencias LGPL/GPL de FFmpeg; se instala aparte si se quieren notas de voz reales |
| Sidecar Node y Chromium | requiere Node ≥ 22.12, ~170 MB de Chromium y 300–500 MB de RAM; el bundle incluye las fuentes y `clinic-wa whatsapp link` lo prepara |
| `node_modules` | se reconstruye con `npm ci` en el equipo del usuario |
| Modelos Ollama (`qwen2.5`, `bge-m3`) | se descargan con `ollama pull`; no se empaquetan pesos |
| Modelo Whisper | se descarga con `clinic-wa voice fetch-model` y se verifica su SHA-256 |

La nota de licencias completa —incluida la *bootloader exception* de PyInstaller y FFmpeg— está en
[THIRD_PARTY.md](THIRD_PARTY.md).

## Estado de verificación

`PENDING (external)`: el host de desarrollo es Linux y GitHub Actions está bloqueado por el límite de
facturación de la cuenta, así que en esta ronda solo se construyó y smoke-testeó el bundle Linux.
Los bundles `windows-x64` y `macos-arm64`, el smoke de sus instaladores y la publicación del Release
quedan para cuando CI pueda ejecutar la matriz; no se creó ningún tag en ese estado. El bundle Linux,
el wheel, el sdist y el flujo de instalación POSIX sí se verificaron localmente.
