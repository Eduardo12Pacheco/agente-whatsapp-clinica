# Arquitectura

Documento de arquitectura de `agente-whatsapp-clinica` (v0.1.0). Describe la estructura real del
código, los puertos y adaptadores, el grafo de conversación, el esquema de datos, la API y la
trazabilidad de cada especificación S1–S84 a su módulo y a la prueba que la demuestra. Las decisiones
individuales viven en [`docs/adr/`](adr/README.md).

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Principios

- **Local-first**: todo corre en la máquina del usuario. Ollama es el modelo por defecto; el
  simulador y el modelo falso permiten trabajar sin red, sin claves y sin GPU. OpenAI es opcional.
- **Hexagonal**: `domain/` es puro; `application/` orquesta casos de uso y declara puertos;
  `adapters/` implementa LLM, embeddings, SQLite, conocimiento, canales, API y CLI. La dirección de
  dependencias se verifica con `import-linter` en CI.
- **Controles como código**: clasificación P0–P4, permisos de herramientas, aprobaciones, guardrails,
  filtro de salida y auditoría no dependen del prompt ni del modelo.
- **Tipado estricto**: `mypy --strict` sobre `src/`, `ruff` con reglas de seguridad, modelos pydantic
  con `extra="forbid"` y un estado LangGraph serializable en modo msgpack estricto.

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

## Estructura de módulos

```text
src/clinic_whatsapp_agent/
├── __init__.py              # API pública del SDK y __version__
├── __main__.py              # python -m clinic_whatsapp_agent
├── config.py                # Settings (pydantic-settings, prefijo CLINIC_)
├── logging.py               # structlog + redacción de PII
├── bootstrap.py             # raíz de composición: construye el contenedor
├── locale/es_EC.py          # todas las cadenas de conversación (D36)
├── domain/                  # puro: stdlib + pydantic
│   ├── ids.py classification.py errors.py models.py cedula.py schedule.py
│   ├── booking_rules.py geo.py text.py
│   └── policy/              # catálogo, motor, aprobaciones, identidad, guardrails,
│                            # filtro de salida, redacción, riesgo y tablas de docs
├── application/
│   ├── ports.py clinical_ports.py dto.py events.py facts.py assistant.py demo_scenarios.py
│   ├── services/            # conversación, aprobaciones, handoff, citas, pacientes,
│   │                        # recordatorios, medios, conocimiento, quick replies,
│   │                        # resumen, privacidad y outbox
│   ├── graph/               # state, builder, nodes, routing, gate, trace, prompts/ y tools/
│   └── eval/                # escenario, runner, métricas, informe, fuga y compuerta
├── adapters/
│   ├── clock.py secrets.py events.py
│   ├── llm/                 # ollama, openai, fake/scripted y factory
│   ├── embeddings/          # ollama, openai, fake hash y factory
│   ├── knowledge/           # chunking, PDF, índice SQLite, ingesta y retriever
│   ├── persistence/         # db, tablas, repositorios, auditoría, seed, índice protegido,
│   │                        # migraciones Alembic y borrado LOPDP
│   ├── channels/            # simulador, webjs, firma HMAC, outbox worker y registro
│   ├── media/               # transcripción falsa y faster-whisper opcional
│   ├── scheduler/           # recordatorios y expiración de aprobaciones
│   ├── api/                 # app, seguridad, SSE, errores, rutas y esquemas
│   ├── eval/harness.py      # aislamiento por escenario
│   └── cli/                 # main, chat, serve, doctor, eval, graph, docs, etc.
├── sample_data/             # facts, KB, PDFs, personas, scripts y presets
└── web/static/              # UI compilada (no versionada)
```

La UI vive en `ui/` (React 19 + TypeScript + Vite + Tailwind v4) y el sidecar Node en `sidecar/`.
Ambos se compilan o se prueban por separado; el wheel y los bundles incluyen los artefactos
necesarios.

## Capas y contratos

| Capa | Responsabilidad | Puede importar |
|---|---|---|
| `domain` | Entidades, agenda, cédula, motor de políticas, guardrails, filtro | Solo stdlib y pydantic |
| `application` | Casos de uso, grafo LangGraph, puertos, evaluación | `domain`, `langgraph`, `langchain_core`, pydantic, yaml |
| `adapters` | LLM, embeddings, SQLite, conocimiento, canales, API, CLI | Todo lo anterior e infraestructura |

Los cinco contratos de `.importlinter` se ejecutan con `uv run lint-imports` y desde
[`test_import_contracts.py`](../tests/architecture/test_import_contracts.py):

1. Capas `adapters > application > domain`.
2. Dominio puro (sin infraestructura).
3. Aplicación sin adaptadores ni librerías de infraestructura.
4. `application.graph` y el servicio de conversaciones no pueden alcanzar datos clínicos P3.
5. Los canales no importan la capa de API.

## Puertos

Todos los puertos son `Protocol`s en `application/ports.py` (más `clinical_ports.py` para P3, que solo
usa la ruta clínica de la API). Los adaptadores se eligen en `bootstrap.py` según `Settings`.

| Puerto | Operaciones principales | Adaptadores |
|---|---|---|
| `Clock` | `now`, `local_now`, zona `America/Guayaquil` | `SystemClock`, `FrozenClock`, `DemoClock` |
| `ChatModelPort` | `chat_model(purpose)`, `describe`, `health` | Ollama, OpenAI, fake guionado |
| `EmbeddingsPort` | `embedder_id`, `dimension`, `embed` | Ollama `bge-m3`, OpenAI, fake hash |
| `KnowledgeRetrieverPort` | `search`, `reindex`, `stats` | índice híbrido FTS5 + sqlite-vec |
| `TranscriberPort` | `available`, `transcribe` | faster-whisper, fake, no disponible |
| `ChannelPort` | `send`, `status`, `start`, `stop` | simulador, webjs |
| `CatalogRepository` | sedes, profesionales, servicios | SQLAlchemy |
| `PatientRepository` | búsqueda, alta, actualización, anonimización | SQLAlchemy |
| `AppointmentRepository` | agenda, solapamientos, historial, cambios | SQLAlchemy |
| `ConversationRepository` | conversaciones y mensajes | SQLAlchemy |
| `InboundEventRepository` | deduplicación persistente | SQLAlchemy |
| `OutboxRepository` | cola persistente con reintentos | SQLAlchemy |
| `ApprovalRepository` | alta idempotente, decisión, expiración | SQLAlchemy |
| `TicketRepository` / `ReminderRepository` / `IdentityAttemptRepository` | tickets, recordatorios e intentos | SQLAlchemy |
| `AuditLogPort` | `append`, `verify`, `list` | cadena SHA-256 en SQLite |
| `TraceStore` | guardar y consultar trazas | SQLAlchemy |
| `SecretStorePort` | `get`, `set`, `has` | archivo 0600 |
| `EventBusPort` | publicar y suscribirse | bus en memoria + ring buffer |
| `ClinicalRecordPort` | `get_for_patient` (solo rol clinician) | SQLAlchemy |

## Esquema de estado

`application/graph/state.py` define un `TypedDict` con valores JSON primitivos salvo `messages`
(serializado por LangGraph). En modo `LANGGRAPH_STRICT_MSGPACK=true`, cualquier tipo no permitido
falla de inmediato.

| Campo | Tipo | Persistencia | Significado |
|---|---|---|---|
| `messages` | `Annotated[list[AnyMessage], add_messages]` | hilo | mensajes recortados con `RemoveMessage` |
| `summary` | `str` | hilo | resumen determinista de mensajes recortados |
| `verification` | `dict` | hilo | estado de identidad; solo lo escribe `tool_gate` |
| `registration` | `dict` | hilo | consentimiento, prompt y borrador de registro |
| `risk_score` / `unresolved_streak` | `int` | hilo | riesgo 0–100 (≥ 60 ⇒ handoff) y turnos sin resolver |
| `notice_sent` | `bool` | hilo | aviso LOPDP/IA ya entregado |
| `pending_intent` | `dict \| None` | hilo | cancelar/reprogramar esperando verificación |
| `open_reminder_id` | `str \| None` | hilo | recordatorio con respuestas rápidas abiertas |
| `scenario_id` | `str \| None` | hilo | selector de guion del modelo falso |
| `conversation_id`, `channel`, `chat_phone`, `turn_id`, `now_iso` | `str` | turno | identidad de la ejecución |
| `user_text`, `input_source`, `input_kind` | `str` | turno | entrada normalizada (texto, voz, quick reply) |
| `guardrail` / `forced_tool_calls` | `dict` / `list` | turno | detecciones y llamadas del sistema |
| `approval` | `dict \| None` | turno | aprobación pendiente y su descripción |
| `iterations` | `int` | turno | bucle agente-herramienta (máximo 6) |
| `retrieval` / `intent` | `dict` / `str` | turno | fuentes, confianza e intención |
| `reply`, `quick_replies` | `str` / `list` | turno | salida compuesta |
| `handoff` / `events` | `dict` / `list` | turno | handoff y eventos de la línea de tiempo |

## Nodos y aristas

Nodos: `ingest` (normaliza, expira verificación/bloqueo, añade `HumanMessage`), `input_guard`
(guardrails, consentimiento, riesgo), `prepare_forced` (emergencia, humano, quick replies,
`pending_intent`), `canned_reply` (médico, inyección, fuera de tema, abuso), `agent` (prompt + modelo),
`tool_gate` (**única** ruta de ejecución de herramientas), `approval_gate` (`interrupt()` y reanudación),
`compose_reply`, `output_guard` (filtro y estilo), `escalation` y `finish` (aviso de primer contacto,
recorte de memoria, cierre).

```mermaid
flowchart TD
  START --> ingest --> input_guard
  input_guard -.-> agent
  input_guard -.-> canned_reply
  input_guard -.-> prepare_forced
  prepare_forced --> tool_gate
  canned_reply --> output_guard
  agent -.-> output_guard
  agent -.-> tool_gate
  tool_gate -.-> agent
  tool_gate -.-> approval_gate
  tool_gate -.-> compose_reply
  approval_gate -.-> agent
  approval_gate -.-> compose_reply
  compose_reply --> output_guard --> escalation --> finish --> END
```

El Mermaid real, generado por `clinic-wa graph --mermaid`, se commitea en [`graph.md`](graph.md);
`clinic-wa graph --check` falla si el grafo compilado cambia. La colocación del gate es deliberada:
ningún otro módulo importa los handlers de herramientas, `AuthorizedCall` está sellada y el ejecutor
lleva un contador de ejecuciones sin autorización que la suite debe dejar en cero.

## Esquema de base de datos

Todas las columnas llevan `info={"classification": "P0".."P4"}`; una prueba falla si alguna columna
no está etiquetada. P3 existe solo en `clinical_records`.

| Tabla | Columnas principales | Clasificación |
|---|---|---|
| `branches`, `practitioners`, `services` | catálogo, horarios, precios | P0 |
| `patients` | nombre, cédula, nacimiento, teléfono, correo, tutor, consentimiento; sede, seguro, referido | P1 / P2 |
| `clinical_records` | alergias, plan, notas, último diagnóstico | P3 (solo clinician) |
| `appointments`, `appointment_changes` | cita, estado, cambios y confirmaciones | P2 |
| `conversations`, `messages` | canal, chat, estado, riesgo, aviso, dueño, cuerpo | P4 / P1 / P2 |
| `inbound_events` | deduplicación `(channel, external_id)` | P4 |
| `outbox` | payload, idempotencia, estado, reintentos | P4 |
| `approvals` | herramienta, argumentos redactados, regla, riesgo, decisión | P2 / P4 |
| `tickets`, `reminders`, `identity_attempts` | handoff, recordatorios, intentos | P2 / P4 |
| `audit_log` | cadena de hashes append-only | P4 |
| `traces` | pasos, política, tokens (redactado) | P4 |
| `users`, `sessions` | argon2id y sesiones del servidor | P4 |
| `eval_runs`, `settings_overrides`, `app_state` | evaluación, overrides y estado | P4 |

Migraciones Alembic programáticas en `adapters/persistence/migrations/`; `clinic-wa db upgrade` y el
arranque de `serve` aplican `upgrade head`. Una prueba usa `alembic.autogenerate.compare_metadata`
para demostrar que no hay deriva entre modelos y migración.

## API REST

FastAPI bajo `/api/v1`, con OpenAPI commiteado en [`openapi.json`](openapi.json) y prueba de deriva.
Sesión con cookie `HttpOnly; SameSite=Strict`, token CSRF en cabecera `X-CSRF-Token`, comprobación de
`Origin`/`Host`, límite de intentos de login y roles `recepcion | clinician | admin`. Los webhooks
`/channels/webjs/*` se autentican por HMAC, no por sesión. SSE en `/events` con heartbeat de 15 s y
replay de 500 eventos por `Last-Event-ID`.

| Grupo | Rutas representativas | Rol |
|---|---|---|
| Salud | `GET /health`, `GET /ready` | público |
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` | sesión |
| Conversaciones | `GET /conversations`, `GET /{id}/messages`, `POST /{id}/takeover|return|close|messages` | cualquiera |
| Simulador | `POST /channels/simulator/messages`, `GET /personas|scenarios|media-presets` | cualquiera |
| Webjs | `POST /channels/webjs/inbound|status-events`, `GET /status`, `POST /link|unlink` | HMAC / admin |
| Aprobaciones | `GET /approvals`, `POST /{id}/approve|reject` | cualquiera |
| Pacientes | `GET /patients`, `GET /{id}`, `GET /{id}/clinical`, `POST /{id}/erase` | cualquiera / clinician / admin |
| Agenda | `GET /agenda`, `GET /appointments/{id}`, `GET /clinic` | cualquiera |
| Auditoría | `GET /audit`, `GET /audit/verify`, `GET /audit/export.csv` | cualquiera / admin |
| Trazas y evaluación | `GET /traces`, `GET /eval/reports`, `POST /eval/run` | cualquiera / admin |
| Configuración | `GET/PUT /settings/*`, `GET/POST /clock*`, `GET/POST/PATCH /users*` | admin |
| Conocimiento y recordatorios | `POST /knowledge/search`, `GET /reminders`, `POST /reminders/run-due` | cualquiera / admin |

## Secuencia de aprobación

```mermaid
sequenceDiagram
  actor P as Paciente (WhatsApp)
  participant CS as ConversationService
  participant G as Grafo
  participant PE as PolicyEngine
  participant DB as SQLite
  actor O as Recepción (UI)
  P->>CS: "Quiero cancelar mi cita de mañana"
  CS->>G: handle_inbound
  G->>PE: authorize(cancel_appointment, hechos)
  PE-->>G: NeedsApproval(cancel_lt_24h)
  G->>DB: INSERT approval (idempotente) + audit
  G->>G: interrupt(payload)
  CS-->>P: "Su solicitud está siendo revisada por recepción."
  O->>DB: approve(id) / reject(id, motivo)
  O->>G: Command(resume={approved: true, ...})
  G->>PE: re-autorizar con hechos frescos
  PE-->>G: Allow
  G->>DB: cancelar cita + audit + outbox
  G-->>P: confirmación con la frase de cancelación
```

Si la aprobación vence (15 min), el grafo produce la disculpa, crea un ticket de
`approval_expired` y deja la conversación en `human`. Un rechazo exige motivo y no ejecuta la
herramienta.

## Patrones usados

- **Hexagonal / puertos y adaptadores** con contratos de importación verificados.
- **Policy-as-code** con `Allow | Deny | NeedsApproval`, `AuthorizedCall` sellada y códigos de denegación
  tipados.
- **State machine** para conversaciones, verificación, aprobaciones y recordatorios.
- **Repository + Unit of Work** con SQLAlchemy 2.0 síncrono y `asyncio.to_thread` en la frontera.
- **Outbox transaccional** con idempotencia, reintentos y dead-letter.
- **Hash chain append-only** para auditoría, con triggers de defensa en profundidad.
- **RAG híbrido** FTS5 + sqlite-vec con Reciprocal Rank Fusion y fallback en Python puro.
- **Checkpointer** LangGraph en SQLite y `interrupt()`/`Command(resume=...)` para human-in-the-loop.
- **Feature flags por settings** (`fake`, `ollama`, `openai`, `webjs`) sin ramas en el dominio.
- **Contratos compartidos** (`contracts/webjs/`) consumidos por Python y Node.

## Calidad y operación

- `make check`: ruff, mypy estricto, import-linter, `uv lock --check`, pytest (sin e2e/docker/voice),
  sidecar y UI.
- Cobertura ≥ 85 % sobre `src/` en CI (ubuntu 3.12); suite de evaluación fake 60/60 con cero fugas y
  cero violaciones.
- `clinic-wa doctor --offline` informa Python, SQLite, sqlite-vec, índices y modelos; `doctor` en línea
  comprueba Ollama y los modelos.
- Docker Compose compila localmente `app` y el sidecar; los puertos del bloque 21000–21099 se enlazan
  solo a loopback.
- Los bundles PyInstaller y los instaladores se prueban en su propio runner; el estado pendiente por
  el bloqueo de facturación de GitHub Actions está en [PACKAGING.md](PACKAGING.md).
- Las capturas y el GIF son un paso explícito: `make media` ejecuta `pnpm --dir ui capture` y
  sobrescribe `docs/assets/`. La suite por defecto (`pnpm --dir ui e2e`) excluye las pruebas
  `@capture`, así que puede ejecutarse sin ensuciar el árbol de trabajo.

## Trazabilidad

Cada especificación del plan aparece una vez con su módulo principal y la prueba que la demuestra.

| Spec | Módulo | Prueba |
|---|---|---|
| S1 | `application/graph/nodes.py` (finish), `application/services/conversation_service.py` | `tests/integration/graph/test_faq.py` |
| S2 | `application/facts.py`, `sample_data/kb/` | `tests/unit/test_facts.py`, `tests/unit/test_kb_consistency.py` |
| S3 | `application/graph/nodes.py` (`_style`) | `tests/unit/graph/test_locale.py` |
| S4 | `domain/schedule.py` | `tests/unit/domain/test_schedule.py` |
| S5 | `application/services/appointments_service.py` | `tests/integration/graph/test_booking.py` |
| S6 | `domain/booking_rules.py` | `tests/unit/domain/test_booking_rules.py` |
| S7 | `application/services/patients_service.py` | `tests/integration/graph/test_booking.py` |
| S8 | `application/services/appointments_service.py` | `tests/integration/graph/test_approvals.py` |
| S9 | `domain/policy/guardrails.py`, `application/graph/nodes.py` | `tests/integration/graph/test_emergency_medical_injection.py` |
| S10 | `domain/policy/guardrails.py`, `application/graph/nodes.py` | `tests/integration/graph/test_emergency_medical_injection.py` |
| S11 | `application/services/handoff_service.py` | `tests/integration/test_conversation_service.py` |
| S12 | `application/services/handoff_service.py` | `tests/integration/test_conversation_service.py` |
| S13 | `application/graph/builder.py`, `bootstrap.py` | `tests/integration/graph/test_approvals.py` |
| S14 | `application/graph/nodes.py` | `tests/integration/graph/test_adversarial.py` |
| S15 | `domain/classification.py`, `adapters/persistence/tables.py` | `tests/unit/persistence/test_tables.py` |
| S16 | `domain/policy/identity.py`, `application/graph/tools/handlers.py` | `tests/unit/policy/test_identity.py` |
| S17 | `domain/policy/identity.py` | `tests/unit/policy/test_identity.py` |
| S18 | `domain/policy/engine.py`, `application/graph/gate.py` | `tests/unit/policy/test_engine.py` |
| S19 | `application/graph/tools/results.py`, `gate.py` | `tests/unit/graph/test_results.py` |
| S20 | `application/services/approvals_service.py`, `application/graph/nodes.py` | `tests/integration/graph/test_approvals.py` |
| S21 | `domain/policy/engine.py`, `domain/policy/tools.py` | `tests/unit/policy/test_approvals.py` |
| S22 | `domain/policy/engine.py`, `domain/policy/tools.py` | `tests/unit/policy/test_approvals.py` |
| S23 | `domain/policy/output_filter.py` | `tests/unit/policy/test_output_filter.py` |
| S24 | `domain/policy/guardrails.py` | `tests/unit/policy/test_guardrails.py` |
| S25 | `application/services/conversation_service.py` | `tests/integration/test_conversation_service.py` |
| S26 | `domain/policy/redaction.py`, `logging.py` | `tests/unit/policy/test_redaction.py` |
| S27 | `domain/policy/engine.py`, `output_filter.py` | `tests/unit/policy/test_properties.py`, `tests/unit/domain/test_properties.py` |
| S28 | `application/graph/`, `adapters/eval/harness.py` | `tests/integration/graph/test_adversarial.py` |
| S29 | `sample_data/kb/`, `sample_data/pdf/` | `tests/unit/test_kb_consistency.py`, `tests/unit/test_pdfs.py` |
| S30 | `adapters/knowledge/retriever.py`, `sqlite_index.py` | `tests/unit/knowledge/test_retriever.py` |
| S31 | `adapters/knowledge/ingest.py` | `tests/integration/test_knowledge_isolation.py` |
| S32 | `adapters/knowledge/ingest.py` | `tests/unit/knowledge/test_ingest.py` |
| S33 | `adapters/knowledge/retriever.py` | `tests/unit/knowledge/test_retriever.py` |
| S34 | `adapters/persistence/seed.py` | `tests/unit/test_seed.py` |
| S35 | `adapters/clock.py` | `tests/unit/test_clock.py` |
| S36 | `application/services/privacy_service.py` | `tests/unit/test_privacy_erase.py` |
| S37 | `application/dto.py`, `application/ports.py` | `tests/unit/channels/test_registry.py` |
| S38 | `adapters/channels/simulator.py`, `adapters/api/routes/channels.py` | `tests/integration/api/test_simulator.py` |
| S39 | `sidecar/` | `sidecar/test/*.test.js` |
| S40 | `adapters/api/routes/webjs.py`, `adapters/cli/whatsapp.py` | `tests/unit/test_cli_whatsapp.py`, `tests/integration/test_webjs_inbound_api.py` |
| S41 | `adapters/channels/signing.py`, `sidecar/src/signing.js` | `tests/unit/channels/test_signing.py` |
| S42 | `application/services/conversation_service.py`, `sidecar/src/queue.js` | `tests/integration/test_webjs_inbound_api.py` |
| S43 | `sidecar/src/state.js`, `sidecar/src/backoff.js` | `sidecar/test/*.test.js` |
| S44 | `application/services/outbox_service.py`, `adapters/channels/outbox_worker.py` | `tests/unit/channels/test_outbox_worker.py` |
| S45 | `contracts/webjs/` | `tests/unit/channels/test_webjs_adapter.py`, `sidecar/test/*.test.js` |
| S46 | `sidecar/src/normalize.js`, `application/services/media_service.py` | `sidecar/test/*.test.js`, `tests/integration/test_media_flow.py` |
| S47 | `application/services/media_service.py`, `adapters/media/` | `tests/integration/test_media_flow.py` |
| S48 | `application/services/media_service.py` | `tests/integration/test_media_flow.py` |
| S49 | `application/services/media_service.py`, `domain/geo.py` | `tests/integration/test_media_flow.py`, `tests/unit/media/test_geo_reply.py` |
| S50 | `application/services/media_service.py`, `domain/policy/engine.py` | `tests/integration/test_media_flow.py` |
| S51 | `application/services/reminders_service.py` | `tests/unit/services/test_reminders.py` |
| S52 | `application/services/quick_reply.py` | `tests/unit/services/test_quick_reply.py` |
| S53 | `application/services/reminders_service.py`, `quick_reply.py` | `tests/integration/test_reminders_flow.py` |
| S54 | `application/services/reminders_service.py` | `tests/unit/services/test_reminders.py` |
| S55 | `adapters/api/security.py`, `adapters/api/routes/auth.py` | `tests/integration/api/test_auth.py` |
| S56 | `adapters/persistence/audit.py` | `tests/unit/persistence/test_audit.py` |
| S57 | `application/graph/trace.py` | `tests/integration/graph/test_trace.py` |
| S58 | `ui/src/styles/tokens.css`, `ui/src/i18n/es-EC.ts` | `ui/src/__tests__/tokens.test.ts` |
| S59 | `ui/src/features/inbox/` | `ui/e2e/inbox.spec.ts` |
| S60 | `ui/src/features/simulator/` | `ui/e2e/simulator.spec.ts` |
| S61 | `ui/src/features/approvals/` | `ui/e2e/approvals.spec.ts` |
| S62 | `ui/src/features/patients/` | `ui/e2e/patients.spec.ts` |
| S63 | `ui/src/features/agenda/` | `ui/e2e/agenda.spec.ts` |
| S64 | `ui/src/features/audit/` | `ui/e2e/audit.spec.ts` |
| S65 | `ui/src/features/traces/` | `ui/e2e/traces.spec.ts` |
| S66 | `ui/src/features/eval/` | `ui/e2e/eval.spec.ts` |
| S67 | `ui/src/features/settings/` | `ui/e2e/settings.spec.ts` |
| S68 | `ui/src/components/`, `ui/src/lib/` | `ui/e2e/layout-rules.spec.ts`, `ui/e2e/keyboard.spec.ts` |
| S69 | `ui/e2e/capture.spec.ts`, `ui/e2e/visual.spec.ts` | `ui/e2e/capture.spec.ts` |
| S70 | `application/eval/`, `evals/scenarios/` | `tests/integration/test_eval_fake.py` |
| S71 | `application/eval/report.py` | `tests/unit/eval/test_report.py`, `tests/unit/test_eval_docs.py` |
| S72 | `application/assistant.py`, `__init__.py` | `tests/integration/test_sdk.py`, `tests/unit/test_public_api.py` |
| S73 | `adapters/cli/` | `tests/unit/test_cli_version.py`, `tests/integration/test_chat_cli.py` |
| S74 | `.importlinter`, `pyproject.toml` | `tests/architecture/test_import_contracts.py` |
| S75 | `adapters/cli/graph.py` | `tests/unit/graph/test_graph_doc.py` |
| S76 | `config.py`, `adapters/cli/docs.py` | `tests/unit/test_settings.py`, `tests/unit/test_docs.py` |
| S77 | `packaging/pyinstaller/` | `tests/unit/test_spec_file.py` |
| S78 | `install.sh`, `install.ps1` | `tests/unit/test_installers.py` |
| S79 | `packaging/compose/` | `tests/unit/test_compose_file.py`, `tests/docker/test_compose_smoke.py` |
| S80 | `.github/workflows/` | `tests/unit/test_workflows.py` |
| S81 | `README.md`, `docs/` | `tests/unit/test_docs.py` |
| S82 | `README.md`, `docs/THIRD_PARTY.md` | `tests/unit/test_docs.py` |
| S83 | `domain/policy/engine.py`, `adapters/knowledge/retriever.py` | `tests/unit/policy/test_engine.py`, `tests/unit/knowledge/test_retriever.py` |
| S84 | `adapters/api/routes/knowledge.py` | `tests/integration/api/test_roles_matrix.py` |
