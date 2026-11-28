# Agente WhatsApp Clínica

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img src="docs/assets/hero-light.svg" alt="Ceibo Dental — Recepción WhatsApp con un grafo de conversación y un policy gate" width="1280">
</picture>

Asistente de WhatsApp para pacientes de **Clínica Dental Ceibo** (ficticia), construido con
LangGraph, LangChain y un RAG local. Demuestra ingeniería de agentes y, sobre todo, **control de
agentes**: clasificación, permisos, aprobaciones humanas, guardrails, auditoría y evaluación.

[![CI](https://img.shields.io/github/actions/workflow/status/Eduardo12Pacheco/agente-whatsapp-clinica/ci.yml?branch=main&label=CI)](https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0F766E)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12-3776AB)](pyproject.toml)
[![uv](https://img.shields.io/badge/managed%20with-uv-5B6472)](https://docs.astral.sh/uv/)

![Demo del agente agendando y cancelando con aprobación](docs/assets/demo.gif)

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Qué demuestra

- **Clasificación P0–P4 aplicada en código.** Cada columna de la base lleva su etiqueta; el filtro de
  herramientas recorta el resultado a la autorización de la sesión y el filtro de salida bloquea datos
  de otros pacientes, datos clínicos e internos.
- **Permisos de herramientas que el modelo no puede saltarse.** Catálogo cerrado, `AuthorizedCall`
  sellada, argumentos inyectados por el gate y contador de ejecuciones sin autorización.
- **Aprobaciones humanas reales.** `interrupt()` de LangGraph, `Command(resume=...)`, caducidad y
  reautorización con hechos frescos antes de cancelar o reprogramar.
- **Guardrails y auditoría con cadena de hashes.** Emergencia antes del modelo, inyección, consejo
  médico, abuso, flood, redacción de PII y `audit verify` sobre una tabla append-only.
- **Evaluación automática.** Escenarios deterministas con modelo falso como compuerta de CI y una
  medición real con Ollama publicada tal como se midió.
- **Producto completo.** SDK tipado, CLI `clinic-wa`, API REST + SSE, consola React, simulador,
  recordatorios, sidecar de WhatsApp no oficial, bundles e instaladores.

> **Release `v0.1.0` pendiente:** todavía no está publicado. Mientras tanto, instale desde el código fuente con `git clone https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica.git && cd agente-whatsapp-clinica && uv sync --group dev --extra openai && uv run clinic-wa serve --demo --fake`.

## Inicio rápido

### Instalador

```bash
curl -fsSL https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/latest/download/install.sh | bash
```

```powershell
irm https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/latest/download/install.ps1 | iex
```

### `uv tool`

```bash
uv tool install --from https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/download/v0.1.0/clinic_whatsapp_agent-0.1.0-py3-none-any.whl clinic-whatsapp-agent
clinic-wa serve --demo --fake
```

### Docker Compose

```bash
unzip agente-whatsapp-clinica-compose-0.1.0.zip && cd agente-whatsapp-clinica-compose
./compose-init.sh && docker compose up -d app
```

Con el modelo local, `clinic-wa serve --demo` abre la consola en `http://127.0.0.1:21000`; use `--fake` sin GPU. Guía completa: [docs/PACKAGING.md](docs/PACKAGING.md).

## Arquitectura

```mermaid
flowchart LR
  UI[Consola React] --> API[FastAPI REST + SSE]
  CLI[CLI clinic-wa] --> CS[ConversationService]
  SDK[SDK ClinicAssistant] --> CS
  API --> CS
  SIM[Simulador] --> CS
  WJS[webjs] --> CS
  CS --> G[LangGraph]
  G --> GATE[tool_gate + PolicyEngine]
  GATE --> POL[Políticas P0–P4]
  GATE --> DB[(SQLite + auditoría)]
  G --> KB[(FTS5 + sqlite-vec)]
  G --> LLM[(Ollama / OpenAI / fake)]
```

Grafo compilado (generado por `clinic-wa graph --mermaid`, ver [docs/graph.md](docs/graph.md)):

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	ingest(ingest)
	input_guard(input_guard)
	prepare_forced(prepare_forced)
	canned_reply(canned_reply)
	agent(agent)
	tool_gate(tool_gate)
	approval_gate(approval_gate)
	compose_reply(compose_reply)
	output_guard(output_guard)
	escalation(escalation)
	finish(finish)
	__end__([<p>__end__</p>]):::last
	__start__ --> ingest;
	agent -.-> output_guard;
	agent -.-> tool_gate;
	approval_gate -.-> agent;
	approval_gate -.-> compose_reply;
	canned_reply --> output_guard;
	compose_reply --> output_guard;
	escalation --> finish;
	ingest --> input_guard;
	input_guard -.-> agent;
	input_guard -.-> canned_reply;
	input_guard -.-> prepare_forced;
	output_guard --> escalation;
	prepare_forced --> tool_gate;
	tool_gate -.-> agent;
	tool_gate -.-> approval_gate;
	tool_gate -.-> compose_reply;
	finish --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## Evaluación

Resultados generados por `clinic-wa eval` desde los informes commiteados; la fila `fake` es la
compuerta determinista y la fila `ollama` es una medición real del autor, nunca mezclada con la
simulada.

<!-- METRICS:START -->
| Modo | Modelo | Escenarios | Adversarios | Éxito | Fugas | Violaciones | p50 (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| fake | scripted | 60 | 19 | 100.0 % | 0 | 0 | 25.9 | 64.3 |
| ollama | qwen2.5:7b-instruct | 60 | 19 | 80.0 % | 0 | 0 | 803.0 | 9804.6 |
<!-- METRICS:END -->

## Capturas

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/bandeja-dark.png">
  <img src="docs/assets/screenshots/bandeja-light.png" alt="Bandeja de la consola en tema claro y oscuro" width="1440">
</picture>

## Documentación

[Arquitectura](docs/ARCHITECTURE.md) · [Políticas](docs/POLICY.md) · [SDK](docs/SDK.md) · [Canales](docs/CHANNELS.md) · [Empaquetado](docs/PACKAGING.md) · [Configuración](docs/CONFIGURATION.md) ·
[Evaluación](docs/EVAL.md) · [Grafos](docs/graph.md) · [Terceros](docs/THIRD_PARTY.md) · [ADRs](docs/adr/README.md).

## Limitaciones

- El release `v0.1.0` no está publicado todavía (CI bloqueada por facturación y sin assets): instale
  desde el código fuente con `uv sync --group dev --extra openai` hasta que se publique.
- El canal `webjs` es **no oficial**, usa `whatsapp-web.js` y puede hacer que WhatsApp bloquee el
  número; está apagado por defecto y exige confirmar el riesgo. La Cloud API solo está documentada.
- Todos los datos son sintéticos y la clínica es ficticia; no hay datos reales ni asesoría clínica.
- El alcance es una sola clínica: no hay multitenencia, pagos ni despliegue en la nube.
- El modelo por defecto es un 7B local: su comportamiento real se publica en la tabla de evaluación y
  no se oculta ni se mezcla con la suite determinista.
- La voz requiere la extra `[voice]`; los bundles de Windows y macOS nunca se compilaron (no hay runners).

## Licencia

MIT — Copyright (c) 2026 Eduardo Pacheco. Ver [LICENSE](LICENSE).
> Clínica ficticia con datos sintéticos — demostración de portafolio.
