# Arquitectura

Estado: **esqueleto de la tarea T1**. Este documento crecerá con el resto de las tareas
(SDK, API, UI, empaquetado). Las decisiones detalladas viven en `docs/adr/`.

## Principios

- **Local-first**: todo funciona en la máquina del usuario, sin cuentas ni servicios obligatorios.
- **Hexagonal**: `domain/` es puro; `application/` orquesta casos de uso y declara puertos;
  `adapters/` implementa infraestructura (LLM, persistencia, canales, API, CLI).
- **Controles como código**: clasificación P0–P4, permisos de herramientas, aprobaciones, guardrails,
  filtro de salida y auditoría no dependen del prompt.
- **Tipado estricto**: `mypy --strict` sobre `src/`, `ruff` con reglas de seguridad y contratos de
  importación verificados en CI.

## Vista de componentes

```mermaid
flowchart LR
  subgraph In[Interfaces]
    CLI[CLI clinic-wa]:::i
    API[FastAPI REST + SSE]:::i
    UI[React console]:::i
    SDK[SDK ClinicAssistant]:::i
  end
  subgraph Ch[Channels]
    SIM[Simulator]:::c
    WJS[webjs adapter]:::c
    SC[Node sidecar<br/>whatsapp-web.js]:::c
  end
  subgraph App[Application]
    CS[ConversationService]
    G[LangGraph graph]
    GATE[tool_gate + PolicyEngine]
    SV[Approvals · Handoff · Reminders · Media]
  end
  subgraph Dom[Domain pure]
    POL[Policy engine · guardrails · output filter]
    SCH[Schedule · booking rules · cédula]
  end
  subgraph Ad[Adapters]
    LLM[(Ollama / OpenAI / Fake)]
    DB[(SQLite clinic.sqlite + checkpoints)]
    KB[(sqlite-vec + FTS5 indexes)]
    AUD[(hash-chained audit)]
  end
  UI --> API
  CLI --> CS
  SDK --> CS
  API --> CS
  SIM --> CS
  WJS --> CS
  SC <-->|HMAC localhost HTTP| WJS
  CS --> G --> GATE --> POL
  GATE --> SCH
  G --> LLM
  GATE --> DB
  G --> KB
  CS --> SV --> DB
  GATE --> AUD
  classDef i fill:#E6F4F2,stroke:#0F766E
  classDef c fill:#F1F3F6,stroke:#5B6472
```

## Capas y contratos

| Capa | Responsabilidad | Puede importar |
|---|---|---|
| `domain` | Entidades, reglas de agenda, cédula, motor de políticas, guardrails | Solo stdlib y pydantic |
| `application` | Casos de uso, grafo LangGraph, puertos, evaluación | `domain`, `langgraph`, `langchain_core`, pydantic, yaml |
| `adapters` | LLM, embeddings, SQLite, conocimiento, canales, API, CLI | Todo lo anterior e infraestructura |

Los cinco contratos de `.importlinter` se ejecutan con `uv run lint-imports` y también desde
`tests/architecture/test_import_contracts.py`:

1. Capas `adapters > application > domain`.
2. Dominio puro (sin infraestructura).
3. Aplicación sin adaptadores ni librerías de infraestructura.
4. `application.graph` y el servicio de conversaciones no pueden alcanzar datos clínicos (P3).
5. Los canales no importan la capa de API.

## Estructura de módulos

```text
src/clinic_whatsapp_agent/
├── __init__.py          # versión y futura API pública
├── __main__.py          # python -m clinic_whatsapp_agent
├── config.py            # Settings (pydantic-settings, prefijo CLINIC_)
├── logging.py           # logging estructurado
├── domain/              # entidades y reglas puras
│   └── policy/          # catálogo, motor, guardrails, filtro, redacción
├── application/         # puertos, servicios, grafo LangGraph, evaluación
├── adapters/            # LLM, embeddings, conocimiento, persistencia, canales, API, CLI
├── locale/              # cadenas en español de Ecuador
├── sample_data/         # hechos, KB, PDFs y datos sintéticos
└── web/static/          # UI compilada (no versionada)
```

El grafo de conversación, el esquema de estado y los nodos se documentarán aquí y en
`docs/graph.md` cuando se implementen (T8).

## Persistencia

- `clinic.sqlite`: datos de negocio con SQLAlchemy + Alembic y clasificación por columna.
- `checkpoints.sqlite`: estado del grafo con `AsyncSqliteSaver`.
- `knowledge-public.sqlite` / `knowledge-operator.sqlite`: FTS5 + sqlite-vec con RRF.
- `audit_log`: append-only encadenado por SHA-256.
- Todo bajo `${CLINIC_HOME:-<directorio de datos del usuario>}`.

Véase [ADR-0003](adr/0003-sqlite-and-sqlite-vec.md).
