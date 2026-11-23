# ADR-0001: LangGraph en lugar de cadenas simples

## Estado

Aceptada (2026-11-22).

## Context

El asistente necesita conversaciones con estado duradero, llamadas a herramientas, aprobaciones
humanas con pausa y reanudación, memoria con recorte y trazabilidad por nodo. Una cadena lineal de
LangChain resuelve el caso feliz, pero no expresa de forma explícita los ciclos agente-herramienta, la
pausa para aprobación ni la reanudación de un turno interrumpido después de reiniciar el proceso.

La decisión se verificó contra las APIs reales de LangGraph 1.2.24 (leídas de las ruedas): `StateGraph`
con `context_schema`, `interrupt()` / `Command(resume=...)`, `GraphOutput.interrupts`,
`AsyncSqliteSaver`, `aget_state`, `aupdate_state` y exportación Mermaid sin dependencias extra.

## Decision

Se usa un `StateGraph` tipado con estado `ConversationState` (TypedDict) y un nodo `tool_gate` propio
como única ruta de ejecución de herramientas. El checkpointer es `AsyncSqliteSaver` sobre
`checkpoints.sqlite`, con `thread_id = conversation_id`. Las aprobaciones se implementan con
`interrupt()` en un nodo que solo pausa, creando la fila de aprobación en el nodo previo de forma
idempotente. La memoria se recorta con `RemoveMessage` y un resumen determinista.

No se usa `ToolNode`: el grafo de control debe pasar cada llamada por `PolicyEngine.authorize` para que
la autorización no dependa del prompt ni del modelo.

## Consequences

- Positivo: el flujo es explícito, inspeccionable y exportable a Mermaid (`docs/graph.md`, con prueba de
  deriva); las aprobaciones y la persistencia son parte del diseño, no un añadido.
- Positivo: los nodos se prueban de forma aislada y el estado serializable se valida en modo estricto
  de msgpack.
- Costo: hay que gestionar versiones de LangGraph y el ciclo de vida de la conexión `aiosqlite`; se
  documenta en el código y se cierra explícitamente.
- Riesgo aceptado: el estado guarda solo primitivas JSON y mensajes de LangChain; cualquier objeto
  nuevo debe pasar por una prueba con `LANGGRAPH_STRICT_MSGPACK=true`.

## Alternatives considered

- **Cadena LangChain con memoria**: simple, pero sin interrupciones reanudables ni auditoría por nodo.
- **Máquina de estados propia**: control total, pero reimplementa persistencia, streaming y
  reanudación, con más superficie de error.
- **Framework de agentes propietario**: descartado por dependencia de nube y por la restricción
  local-first del proyecto.
