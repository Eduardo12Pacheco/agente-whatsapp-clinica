# Third-party notices

Generado por `scripts/generate_third_party.py`; no editar a mano. El código propio
es MIT (ver `LICENSE`). Este documento se produce sin red: las versiones de Python
salen de `uv.lock`, las de la UI de `pnpm licenses list --prod` y las del sidecar de
`sidecar/package-lock.json` (solo el árbol de producción).

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Componentes con licencias especiales

- **PyInstaller** (`6.22.3`) usa GPLv2-or-later con la *bootloader exception*: los
  binarios resultantes pueden distribuirse con la licencia del proyecto (MIT). Solo
  interviene en la construcción de los bundles; no se importa en tiempo de ejecución.
- **FFmpeg**, empaquetado dentro de `av`/`faster-whisper` en la extra opcional `[voice]`,
  puede incluir componentes LGPL/GPL. La extra `[voice]` no forma parte de los bundles
  PyInstaller; se instala aparte y su licencia queda sujeta a la distribución de FFmpeg.
- **Chromium** (Puppeteer o el paquete del sistema dentro del sidecar Docker) es
  BSD-3-Clause junto con licencias de terceros. No se empaqueta en el wheel ni en los
  bundles; solo lo usa el canal no oficial `webjs` cuando se activa.

## Dependencias Python (runtime, extras y tooling)

| Paquete | Versión | Licencia |
|---|---|---|
| aiosqlite | 0.22.1 | MIT |
| alembic | 1.20.1 | MIT |
| altgraph | 0.17.5 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| ast-serialize | 0.13.1 | MIT |
| attrs | 26.1.0 | MIT |
| av | 15.1.0 | BSD-3-Clause (FFmpeg inside is LGPL/GPL) |
| boolean-py | 5.0 | BSD-2-Clause |
| cachecontrol | 0.15.0 | Apache-2.0 |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| clinic-whatsapp-agent | 0.1.0 | MIT |
| colorama | 0.4.6 | BSD-3-Clause |
| coverage | 7.17.4 | Apache-2.0 |
| ctranslate2 | 4.9.1 | MIT |
| cyclonedx-python-lib | 11.12.0 | Apache-2.0 |
| defusedxml | 0.7.1 | PSF-2.0 |
| distro | 1.9.0 | Apache-2.0 |
| fastapi | 0.165.0 | MIT |
| faster-whisper | 1.2.1 | MIT |
| filelock | 4.3.0 | MIT |
| flatbuffers | 25.12.19 | Apache-2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| grimp | 3.20 | BSD |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.16.2 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx2 | 2.16.2 | BSD-3-Clause |
| httpx2-jsfetch | 1.0 | MIT |
| huggingface-hub | 2.4.0 | Apache-2.0 |
| hypothesis | 6.170.17 | MPL-2.0 |
| idna | 3.20 | BSD-3-Clause |
| import-linter | 2.17 | BSD |
| iniconfig | 2.3.1 | MIT |
| jiter | 0.19.0 | MIT |
| jsonpatch | 1.48 | BSD-3-Clause |
| jsonpointer | 3.12 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| langchain-core | 1.8.5 | MIT |
| langchain-ollama | 1.2.0 | MIT |
| langchain-openai | 1.8.5 | MIT |
| langchain-protocol | 0.0.22 | MIT |
| langgraph | 1.2.24 | MIT |
| langgraph-checkpoint | 4.3.2 | MIT |
| langgraph-checkpoint-sqlite | 3.1.3 | MIT |
| langgraph-prebuilt | 1.1.3 | MIT |
| langgraph-sdk | 0.4.14 | MIT |
| langsmith | 0.16.0 | MIT |
| librt | 0.17.0 | MIT |
| license-expression | 30.4.4 | Apache-2.0 |
| macholib | 1.16.4 | MIT |
| mako | 1.4.3 | MIT |
| markdown-it-py | 4.3.0 | MIT |
| markupsafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| msgpack | 1.2.4 | Apache-2.0 |
| mypy | 2.4.1 | MIT |
| mypy-extensions | 1.2.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause |
| ollama | 0.6.3 | MIT |
| onnxruntime | 1.32.0 | MIT |
| openai | 3.57.0 | Apache-2.0 |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) |
| ormsgpack | 1.13.1 | Apache-2.0 OR MIT |
| packageurl-python | 0.17.6 | MIT |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pathspec | 1.1.1 | MPL-2.0 |
| pefile | 2024.8.26 | MIT |
| pillow | 13.0.0 | MIT-CMU |
| pip | 26.3 | MIT |
| pip-api | 0.0.35 | Apache-2.0 |
| pip-audit | 2.10.1 | Apache-2.0 |
| pip-requirements-parser | 32.0.1 | MIT |
| platformdirs | 4.14.8 | MIT |
| pluggy | 1.7.0 | MIT |
| protobuf | 7.36.2 | BSD-3-Clause |
| py-serializable | 2.2.0 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyinstaller | 6.22.3 | GPL-2.0-or-later WITH Bootloader-exception |
| pyinstaller-hooks-contrib | 2026.10 | Apache-2.0 |
| pyparsing | 3.3.3 | MIT |
| pypdf | 7.2.0 | BSD-3-Clause |
| pytest | 9.2.0 | MIT |
| pytest-asyncio | 1.5.0 | Apache-2.0 |
| pytest-cov | 7.1.0 | MIT |
| pytest-timeout | 2.4.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| pyyaml | 6.0.4 | MIT |
| referencing | 0.37.0 | MIT |
| regex | 2026.11.19 | Apache-2.0 AND CNRI-Python |
| reportlab | 5.1.0 | BSD |
| requests | 2.34.2 | Apache-2.0 |
| requests-toolbelt | 1.0.0 | Apache-2.0 |
| respx | 0.23.1 | BSD |
| rich | 15.0.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| ruff | 0.17.6 | MIT |
| setuptools | 84.2.1 | MIT |
| shellingham | 1.5.4 | ISC |
| sniffio | 1.3.1 | MIT |
| sortedcontainers | 2.4.0 | Apache-2.0 |
| sqlalchemy | 2.1.9 | MIT |
| sqlite-vec | 0.1.9 | MIT License, Apache License, Version 2.0 |
| starlette | 1.10.0 | BSD-3-Clause |
| structlog | 26.1.0 | MIT OR Apache-2.0 |
| tenacity | 9.2.1 | Apache-2.0 |
| tiktoken | 0.14.0 | MIT |
| tokenizers | 0.23.3 | Apache-2.0 |
| tomli | 2.5.0 | MIT |
| tomli-w | 1.2.0 | MIT |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typer | 0.29.3 | MIT |
| types-pyyaml | 6.0.12.20261122 | Apache-2.0 |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uuid-utils | 0.19.0 | BSD-3-Clause |
| uvicorn | 0.54.0 | BSD-3-Clause |
| websockets | 17.4 | BSD-3-Clause |
| xxhash | 4.1.0 | BSD-2-Clause |
| zstandard | 0.25.0 | BSD-3-Clause |

## Dependencias JavaScript de la consola (producción)

| Paquete | Versión | Licencia |
|---|---|---|
| @floating-ui/core | 1.8.0 | MIT |
| @floating-ui/dom | 1.8.0 | MIT |
| @floating-ui/react-dom | 2.1.9 | MIT |
| @floating-ui/utils | 0.2.12 | MIT |
| @fontsource-variable/inter | 5.3.0 | OFL-1.1 |
| @fontsource/jetbrains-mono | 5.3.0 | OFL-1.1 |
| @radix-ui/number | 1.1.3 | MIT |
| @radix-ui/primitive | 1.2.0 | MIT |
| @radix-ui/react-arrow | 1.1.17 | MIT |
| @radix-ui/react-collection | 1.2.0 | MIT |
| @radix-ui/react-compose-refs | 1.1.5 | MIT |
| @radix-ui/react-context | 1.3.0 | MIT |
| @radix-ui/react-dialog | 1.3.1 | MIT |
| @radix-ui/react-direction | 1.2.0 | MIT |
| @radix-ui/react-dismissable-layer | 1.2.1 | MIT |
| @radix-ui/react-dropdown-menu | 2.2.1 | MIT |
| @radix-ui/react-focus-guards | 1.2.0 | MIT |
| @radix-ui/react-focus-scope | 1.3.1 | MIT |
| @radix-ui/react-id | 1.1.4 | MIT |
| @radix-ui/react-menu | 2.2.1 | MIT |
| @radix-ui/react-popper | 1.4.0 | MIT |
| @radix-ui/react-portal | 1.2.0 | MIT |
| @radix-ui/react-presence | 1.1.11 | MIT |
| @radix-ui/react-primitive | 2.2.0 | MIT |
| @radix-ui/react-roving-focus | 1.2.1 | MIT |
| @radix-ui/react-scroll-area | 1.4.0 | MIT |
| @radix-ui/react-select | 2.4.1 | MIT |
| @radix-ui/react-slot | 1.5.0 | MIT |
| @radix-ui/react-switch | 1.4.1 | MIT |
| @radix-ui/react-tabs | 1.2.1 | MIT |
| @radix-ui/react-toast | 1.3.1 | MIT |
| @radix-ui/react-tooltip | 1.4.1 | MIT |
| @radix-ui/react-use-callback-ref | 1.1.5 | MIT |
| @radix-ui/react-use-controllable-state | 1.3.0 | MIT |
| @radix-ui/react-use-effect-event | 0.0.5 | MIT |
| @radix-ui/react-use-is-hydrated | 0.1.3 | MIT |
| @radix-ui/react-use-layout-effect | 1.1.4 | MIT |
| @radix-ui/react-use-rect | 1.1.4 | MIT |
| @radix-ui/react-use-size | 1.1.5 | MIT |
| @radix-ui/react-visually-hidden | 1.2.13 | MIT |
| @radix-ui/rect | 1.1.3 | MIT |
| @reduxjs/toolkit | 2.15.0 | MIT |
| @remix-run/route-pattern | 0.22.1 | MIT |
| @standard-schema/spec | 1.1.0 | MIT |
| @standard-schema/utils | 0.3.0 | MIT |
| @tanstack/query-core | 5.108.4 | MIT |
| @tanstack/react-query | 5.108.4 | MIT |
| @types/d3-array | 3.2.2 | MIT |
| @types/d3-color | 3.1.3 | MIT |
| @types/d3-ease | 3.0.2 | MIT |
| @types/d3-interpolate | 3.0.4 | MIT |
| @types/d3-path | 3.1.1 | MIT |
| @types/d3-scale | 4.0.9 | MIT |
| @types/d3-shape | 3.2.0 | MIT |
| @types/d3-time | 3.0.4 | MIT |
| @types/d3-timer | 3.0.2 | MIT |
| @types/use-sync-external-store | 0.0.6 | MIT |
| aria-hidden | 1.2.6 | MIT |
| clsx | 2.1.1 | MIT |
| cmdk | 1.1.1 | MIT |
| cookie-es | 3.1.1 | MIT |
| d3-array | 3.2.5 | ISC |
| d3-color | 3.1.1 | ISC |
| d3-ease | 3.0.2 | BSD-3-Clause |
| d3-format | 3.1.3 | ISC |
| d3-interpolate | 3.0.2 | ISC |
| d3-path | 3.1.1 | ISC |
| d3-scale | 4.0.3 | ISC |
| d3-shape | 3.2.1 | ISC |
| d3-time | 3.1.1 | ISC |
| d3-time-format | 4.1.1 | ISC |
| d3-timer | 3.0.2 | ISC |
| decimal.js-light | 2.5.1 | MIT |
| detect-node-es | 1.1.0 | MIT |
| es-toolkit | 1.53.2 | MIT |
| eventemitter3 | 5.0.4 | MIT |
| get-nonce | 1.0.1 | MIT |
| immer | 11.2.10 | MIT |
| internmap | 2.0.3 | ISC |
| lucide-react | 1.81.0 | ISC |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| react-is | 17.0.2 | MIT |
| react-redux | 9.3.1 | MIT |
| react-remove-scroll | 2.7.2 | MIT |
| react-remove-scroll-bar | 2.3.8 | MIT |
| react-router | 8.5.2 | MIT |
| react-style-singleton | 2.2.3 | MIT |
| recharts | 3.11.1 | MIT |
| redux | 5.0.1 | MIT |
| redux-thunk | 3.1.0 | MIT |
| reselect | 5.2.0 | MIT |
| scheduler | 0.28.0 | MIT |
| tiny-invariant | 1.3.3 | MIT |
| tslib | 2.9.1 | 0BSD |
| use-callback-ref | 1.3.3 | MIT |
| use-sidecar | 1.1.3 | MIT |
| use-sync-external-store | 1.7.0 | MIT |
| victory-vendor | 37.4.1 | MIT AND ISC AND BSD-3-Clause |

## Dependencias JavaScript del sidecar (producción)

| Paquete | Versión | Licencia |
|---|---|---|
| @babel/code-frame | 7.29.7 | MIT |
| @babel/helper-validator-identifier | 7.29.7 | MIT |
| @isaacs/cliui | 8.0.2 | ISC |
| @pinojs/redact | 0.4.0 | MIT |
| @pkgjs/parseargs | 0.11.0 | MIT |
| @puppeteer/browsers | 2.13.0 | Apache-2.0 |
| @puppeteer/browsers/ > ansi-regex | 5.0.1 | MIT |
| @puppeteer/browsers/ > ansi-styles | 4.3.0 | MIT |
| @puppeteer/browsers/ > cliui | 8.0.1 | ISC |
| @puppeteer/browsers/ > emoji-regex | 8.0.0 | MIT |
| @puppeteer/browsers/ > string-width | 4.2.3 | MIT |
| @puppeteer/browsers/ > strip-ansi | 6.0.1 | MIT |
| @puppeteer/browsers/ > wrap-ansi | 7.0.0 | MIT |
| @puppeteer/browsers/ > y18n | 5.0.8 | ISC |
| @puppeteer/browsers/ > yargs | 17.7.3 | MIT |
| @puppeteer/browsers/ > yargs-parser | 21.1.1 | ISC |
| @tootallnate/quickjs-emscripten | 0.23.0 | MIT |
| @types/node | 26.6.11 | MIT |
| @types/yauzl | 2.10.3 | MIT |
| @typescript/typescript-aix-ppc64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-darwin-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-darwin-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-freebsd-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-freebsd-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-arm | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-loong64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-mips64el | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-ppc64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-riscv64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-s390x | 7.0.2 | Apache-2.0 |
| @typescript/typescript-linux-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-netbsd-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-netbsd-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-openbsd-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-openbsd-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-sunos-x64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-win32-arm64 | 7.0.2 | Apache-2.0 |
| @typescript/typescript-win32-x64 | 7.0.2 | Apache-2.0 |
| abort-controller | 3.0.0 | MIT |
| agent-base | 7.1.4 | MIT |
| ansi-regex | 6.6.0 | MIT |
| ansi-styles | 6.2.3 | MIT |
| archiver | 7.0.1 | MIT |
| archiver-utils | 5.0.2 | MIT |
| argparse | 2.0.1 | Python-2.0 |
| ast-types | 0.13.4 | MIT |
| async | 3.2.6 | MIT |
| atomic-sleep | 1.0.0 | MIT |
| b4a | 1.9.0 | Apache-2.0 |
| balanced-match | 1.0.2 | MIT |
| bare-buffer | 3.7.3 | Apache-2.0 |
| bare-events | 2.9.2 | Apache-2.0 |
| bare-fs | 4.8.5 | Apache-2.0 |
| bare-path | 3.1.3 | Apache-2.0 |
| bare-stream | 2.13.4 | Apache-2.0 |
| bare-url | 2.5.8 | Apache-2.0 |
| base64-js | 1.5.1 | MIT |
| basic-ftp | 5.3.1 | MIT |
| bluebird | 3.7.2 | MIT |
| brace-expansion | 2.1.8 | MIT |
| buffer | 6.0.3 | MIT |
| buffer-crc32 | 1.0.0 | MIT |
| callsites | 3.1.0 | MIT |
| camelcase | 5.3.1 | MIT |
| chromium-bidi | 14.0.0 | Apache-2.0 |
| cliui | 6.0.0 | ISC |
| cliui/ > ansi-regex | 5.0.1 | MIT |
| cliui/ > ansi-styles | 4.3.0 | MIT |
| cliui/ > emoji-regex | 8.0.0 | MIT |
| cliui/ > string-width | 4.2.3 | MIT |
| cliui/ > strip-ansi | 6.0.1 | MIT |
| cliui/ > wrap-ansi | 6.2.0 | MIT |
| color-convert | 2.0.1 | MIT |
| color-name | 1.1.4 | MIT |
| compress-commons | 6.0.2 | MIT |
| core-util-is | 1.0.3 | MIT |
| cosmiconfig | 9.0.2 | MIT |
| crc-32 | 1.2.2 | Apache-2.0 |
| crc32-stream | 6.0.0 | MIT |
| cross-spawn | 7.1.2 | MIT |
| cross-spawn/ > which | 2.0.2 | ISC |
| data-uri-to-buffer | 6.0.2 | MIT |
| debug | 4.4.3 | MIT |
| decamelize | 1.2.0 | MIT |
| degenerator | 5.0.1 | MIT |
| devtools-protocol | 0.0.1581282 | BSD-3-Clause |
| dijkstrajs | 1.0.3 | MIT |
| duplexer2 | 0.1.4 | BSD-3-Clause |
| duplexer2/ > readable-stream | 2.3.8 | MIT |
| duplexer2/ > safe-buffer | 5.1.2 | MIT |
| duplexer2/ > string_decoder | 1.1.1 | MIT |
| eastasianwidth | 0.2.0 | MIT |
| emoji-regex | 9.2.2 | MIT |
| end-of-stream | 1.4.5 | MIT |
| env-paths | 2.2.1 | MIT |
| error-ex | 1.3.4 | MIT |
| escalade | 3.2.0 | MIT |
| escodegen | 2.1.0 | BSD-2-Clause |
| esprima | 4.0.1 | BSD-2-Clause |
| estraverse | 5.3.0 | BSD-2-Clause |
| esutils | 2.0.3 | BSD-2-Clause |
| event-target-shim | 5.0.1 | MIT |
| events | 3.3.0 | MIT |
| events-universal | 1.0.1 | Apache-2.0 |
| extract-zip | 2.0.1 | BSD-2-Clause |
| fast-fifo | 1.3.2 | MIT |
| fd-slicer | 1.1.0 | MIT |
| find-up | 4.1.0 | MIT |
| fluent-ffmpeg | 2.1.3 | MIT |
| fluent-ffmpeg/ > async | 0.2.10 | MIT |
| foreground-child | 3.3.1 | ISC |
| fs-extra | 11.3.4 | MIT |
| get-caller-file | 2.0.5 | ISC |
| get-stream | 5.2.0 | MIT |
| get-uri | 6.0.5 | MIT |
| glob | 10.5.0 | ISC |
| graceful-fs | 4.2.12 | BlueOak-1.0.0 |
| http-proxy-agent | 7.0.2 | MIT |
| https-proxy-agent | 7.0.6 | MIT |
| ieee754 | 1.2.1 | BSD-3-Clause |
| import-fresh | 3.3.1 | MIT |
| inherits | 2.0.4 | ISC |
| ip-address | 10.7.6 | MIT |
| is-arrayish | 0.2.1 | MIT |
| is-fullwidth-code-point | 3.0.0 | MIT |
| is-stream | 2.0.1 | MIT |
| isarray | 1.0.0 | MIT |
| isexe | 2.0.0 | ISC |
| jackspeak | 3.4.3 | BlueOak-1.0.0 |
| js-tokens | 4.0.0 | MIT |
| js-yaml | 4.3.2 | MIT |
| json-parse-even-better-errors | 2.3.1 | MIT |
| jsonfile | 6.2.1 | MIT |
| lazystream | 1.0.1 | MIT |
| lazystream/ > readable-stream | 2.3.8 | MIT |
| lazystream/ > safe-buffer | 5.1.2 | MIT |
| lazystream/ > string_decoder | 1.1.1 | MIT |
| lines-and-columns | 1.2.4 | MIT |
| locate-path | 5.0.0 | MIT |
| lodash | 4.18.1 | MIT |
| lru-cache | 10.4.3 | ISC |
| mime | 3.0.0 | MIT |
| minimatch | 9.0.9 | ISC |
| minipass | 7.1.3 | BlueOak-1.0.0 |
| mitt | 3.0.1 | MIT |
| ms | 2.1.3 | MIT |
| netmask | 2.1.2 | MIT |
| node-fetch | 2.7.0 | MIT |
| node-int64 | 0.4.0 | MIT |
| node-webpmux | 3.2.1 | LGPL-3.0-or-later |
| normalize-path | 3.0.0 | MIT |
| on-exit-leak-free | 2.1.2 | MIT |
| once | 1.4.0 | ISC |
| p-limit | 2.3.0 | MIT |
| p-locate | 4.1.0 | MIT |
| p-try | 2.2.0 | MIT |
| pac-proxy-agent | 7.2.0 | MIT |
| pac-resolver | 7.0.1 | MIT |
| package-json-from-dist | 1.0.1 | BlueOak-1.0.0 |
| parent-module | 1.0.1 | MIT |
| parse-json | 5.2.0 | MIT |
| path-exists | 4.0.0 | MIT |
| path-key | 3.1.1 | MIT |
| path-scurry | 1.11.1 | BlueOak-1.0.0 |
| pend | 1.2.0 | MIT |
| picocolors | 1.1.1 | ISC |
| pino | 10.4.0 | MIT |
| pino-abstract-transport | 3.0.0 | MIT |
| pino-std-serializers | 7.1.0 | MIT |
| pngjs | 5.0.0 | MIT |
| process | 0.11.10 | MIT |
| process-nextick-args | 2.0.1 | MIT |
| process-warning | 5.1.1 | MIT |
| progress | 2.0.3 | MIT |
| proxy-agent | 6.5.0 | MIT |
| proxy-agent/ > lru-cache | 7.18.3 | ISC |
| proxy-from-env | 1.1.0 | MIT |
| pump | 3.0.4 | MIT |
| puppeteer | 24.38.0 | Apache-2.0 |
| puppeteer-core | 24.38.0 | Apache-2.0 |
| qrcode | 1.5.4 | MIT |
| quick-format-unescaped | 4.0.4 | MIT |
| readable-stream | 4.8.0 | MIT |
| readdir-glob | 1.1.3 | Apache-2.0 |
| readdir-glob/ > minimatch | 5.1.9 | ISC |
| real-require | 1.0.0 | MIT |
| require-directory | 2.1.1 | MIT |
| require-main-filename | 2.0.0 | ISC |
| resolve-from | 4.0.0 | MIT |
| safe-buffer | 5.2.1 | MIT |
| safe-stable-stringify | 2.5.0 | MIT |
| semver | 7.8.6 | ISC |
| set-blocking | 2.0.0 | ISC |
| shebang-command | 2.0.0 | MIT |
| shebang-regex | 3.0.0 | MIT |
| signal-exit | 4.1.0 | ISC |
| smart-buffer | 4.2.0 | MIT |
| socks | 2.8.11 | MIT |
| socks-proxy-agent | 8.0.5 | MIT |
| sonic-boom | 4.2.1 | MIT |
| source-map | 0.6.1 | BSD-3-Clause |
| split2 | 4.2.0 | ISC |
| streamx | 2.28.1 | MIT |
| string-width | 5.1.2 | MIT |
| string-width-cjs | 4.2.3 | MIT |
| string-width-cjs/ > ansi-regex | 5.0.1 | MIT |
| string-width-cjs/ > emoji-regex | 8.0.0 | MIT |
| string-width-cjs/ > strip-ansi | 6.0.1 | MIT |
| string_decoder | 1.3.0 | MIT |
| strip-ansi | 7.2.0 | MIT |
| strip-ansi-cjs | 6.0.1 | MIT |
| strip-ansi-cjs/ > ansi-regex | 5.0.1 | MIT |
| tar-fs | 3.1.3 | MIT |
| tar-stream | 3.2.2 | MIT |
| teex | 1.0.1 | MIT |
| text-decoder | 1.2.7 | Apache-2.0 |
| thread-stream | 4.2.1 | MIT |
| tr46 | 0.0.3 | MIT |
| tslib | 2.9.1 | 0BSD |
| typed-query-selector | 2.12.4 | MIT |
| typescript | 7.0.2 | Apache-2.0 |
| undici-types | 8.9.0 | MIT |
| universalify | 2.0.1 | MIT |
| unzipper | 0.12.3 | MIT |
| util-deprecate | 1.0.2 | MIT |
| webdriver-bidi-protocol | 0.4.1 | Apache-2.0 |
| webidl-conversions | 3.0.1 | BSD-2-Clause |
| whatsapp-web.js | 1.34.8 | Apache-2.0 |
| whatwg-url | 5.0.0 | MIT |
| which | 1.3.1 | ISC |
| which-module | 2.0.1 | ISC |
| wrap-ansi | 8.1.0 | MIT |
| wrap-ansi-cjs | 7.0.0 | MIT |
| wrap-ansi-cjs/ > ansi-regex | 5.0.1 | MIT |
| wrap-ansi-cjs/ > ansi-styles | 4.3.0 | MIT |
| wrap-ansi-cjs/ > emoji-regex | 8.0.0 | MIT |
| wrap-ansi-cjs/ > string-width | 4.2.3 | MIT |
| wrap-ansi-cjs/ > strip-ansi | 6.0.1 | MIT |
| wrappy | 1.0.2 | ISC |
| ws | 8.23.0 | MIT |
| y18n | 4.0.3 | ISC |
| yargs | 15.4.1 | MIT |
| yargs-parser | 18.1.3 | ISC |
| yargs/ > ansi-regex | 5.0.1 | MIT |
| yargs/ > emoji-regex | 8.0.0 | MIT |
| yargs/ > string-width | 4.2.3 | MIT |
| yargs/ > strip-ansi | 6.0.1 | MIT |
| yauzl | 2.10.0 | MIT |
| yauzl/ > buffer-crc32 | 0.2.13 | MIT |
| zip-stream | 6.0.1 | MIT |
| zod | 3.25.76 | MIT |

## Modelos, fuentes y medios generados

| Recurso | Versión / revisión | Licencia | SHA-256 / digest |
|---|---|---|---|
| `qwen2.5:7b-instruct` (Ollama) | tag `7b-instruct` (4 683 073 952 B) | Apache-2.0 | `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e` |
| `bge-m3` (Ollama) | tag `latest` (1 157 671 200 B) | MIT | `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab` |
| `Systran/faster-whisper-small` | revisión `536b0662742c02347bc0e980a01041f333bce120` | MIT | `3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671` |
| Inter Variable (`@fontsource-variable/inter`) | 5.3.0 | OFL-1.1 | — |
| JetBrains Mono (`@fontsource/jetbrains-mono`) | 5.3.0 | OFL-1.1 | — |
| Chromium (Puppeteer 24.38.0 o sistema) | según distribución | BSD-3-Clause | — |
| PyInstaller bootloader | 6.22.3 | GPL-2.0-or-later WITH Bootloader-exception | — |
| FFmpeg (dentro de `av`) | av 15.1.0 | LGPL/GPL según build | — |

Orígenes: modelos de `https://ollama.com/library/qwen2.5` y `https://ollama.com/library/bge-m3`;
Whisper de `https://huggingface.co/Systran/faster-whisper-small`; fuentes de npm
(`@fontsource-variable/inter`, `@fontsource/jetbrains-mono`); Chromium de
`https://www.chromium.org/Home/`; PyInstaller de `https://pyinstaller.org/`; FFmpeg de
`https://ffmpeg.org/`.

## Medios y datos del repositorio

| Archivo | Origen | Licencia | SHA-256 |
|---|---|---|---|
| `docs/assets/hero-light.svg` | asset propio (generado) | MIT | 8706413831ad21272a9f1c4ea722c5103e2aae6a8f1b9a767d66cc8e5f210c58 |
| `docs/assets/hero-dark.svg` | asset propio (generado) | MIT | a3fb6e5208380831176f2481a279c9462eaec862266e900bab79d132faec781d |
| `docs/assets/demo.gif` | asset propio (generado) | MIT | 34e77bd77bc2f2852d058d9841eb8914ad69ff9abb21ff43cdf58e8a9079ddb6 |
| `docs/assets/screenshots/agenda-dark.png` | captura Playwright | MIT | 322e8747d42e64535bad79556ad26700881105c68fa5b7bf5e4f96c8853b284c |
| `docs/assets/screenshots/agenda-light.png` | captura Playwright | MIT | 6ae1af710e39e4296323cff781cbf4a96946466b95d9a481bb73f8b67bc27202 |
| `docs/assets/screenshots/ajustes-dark.png` | captura Playwright | MIT | 4219e94d9ac6eedff4da462f1b005c703363b54ec467cc22f27cc08824b15c99 |
| `docs/assets/screenshots/ajustes-light.png` | captura Playwright | MIT | b6c060423b43bccc8623b420875c02df3be903393c37e90ba0e59ad91f404207 |
| `docs/assets/screenshots/aprobaciones-dark.png` | captura Playwright | MIT | 812a5a945aeed78379745cdf5f2a564ef8594ac3a9de9ad88b4ded042296c8ab |
| `docs/assets/screenshots/aprobaciones-light.png` | captura Playwright | MIT | 62849625cf986fb975763d714312fbde5101f2dc3dc8d649afa5a3c8efd97369 |
| `docs/assets/screenshots/auditoria-dark.png` | captura Playwright | MIT | 4f74671a8cfbbac13c4d05704d26cddb85a5737b5e21fbd4cb64706ff3633763 |
| `docs/assets/screenshots/auditoria-light.png` | captura Playwright | MIT | 3ff62836fc69a5304a02a04e3dd2390b5b05fbb922e9c122e27462181311897e |
| `docs/assets/screenshots/bandeja-dark.png` | captura Playwright | MIT | 56064accf6166dff3eed4ebcf1c41c4b12ce89c6d8a7b0e601faf9379ae868a1 |
| `docs/assets/screenshots/bandeja-light.png` | captura Playwright | MIT | aee1f8dbcf602b0148751150e861e1545be766790ca3a5033b5c97fde5df12fe |
| `docs/assets/screenshots/evaluacion-dark.png` | captura Playwright | MIT | 537879dd8463ec575fc58bf2629b46daabd17dc3b17993f21b8e6d7a631b12e1 |
| `docs/assets/screenshots/evaluacion-light.png` | captura Playwright | MIT | 2605d254fc35a12dac3c1e106a294857fbd4859dd6b1ca54ee1dbf0f19a5222b |
| `docs/assets/screenshots/pacientes-dark.png` | captura Playwright | MIT | 63487425d3e4b4e7daae44629d084ff31ed3a3f903b0432fc4aefac0fe0bb519 |
| `docs/assets/screenshots/pacientes-light.png` | captura Playwright | MIT | 1ceec0fc124f17be8c7387a3daa343e40d9badc941aac16c4fb29af599d0d9d5 |
| `docs/assets/screenshots/simulador-dark.png` | captura Playwright | MIT | eb7ccdf71304e6cb4c852b68d36ca7463cdddf0dbe55b0eacefbe7952bfe6d69 |
| `docs/assets/screenshots/simulador-light.png` | captura Playwright | MIT | c5bf1582ef78d96db98bee6a2326a4c3bcb6e99a868b55c06d95176e23dc55f3 |
| `docs/assets/screenshots/trazas-dark.png` | captura Playwright | MIT | 3d302bf48bba1d52b6b24530827a438c935e361a5393831ad231872c967079ae |
| `docs/assets/screenshots/trazas-light.png` | captura Playwright | MIT | 63f806f03703832ebc91f73f92aac928b129eb84bf2f9c12c575f8ed9448aefd |
| `sample_data/pdf/cuidados-post-extraccion.pdf` | PDF sintético generado | MIT | 2a0c1368f71755ecabfbd70f0b449d88269daa06551730405c4cd97e8e0126b8 |
| `sample_data/pdf/guia-de-seguros.pdf` | PDF sintético generado | MIT | a576fcd1c77a3cfb2ca9a52f64cde5553825b40063e45f8ea8d3d63d5cb3fcd1 |
| `sample_data/pdf/lista-de-precios.pdf` | PDF sintético generado | MIT | a3b7dfdf147d8839c5eb5f262f059d092f4ffc307f288b1655fa4a695c570003 |

Los datos de pacientes, citas y registros clínicos son sintéticos y se generan con
`clinic-wa seed` a partir de la semilla `20261122`; no contienen datos personales reales.
