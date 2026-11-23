# Architecture Decision Records

Índice de decisiones de arquitectura. Cada ADR usa las secciones **Context**, **Decision**,
**Consequences** y **Alternatives considered**; una prueba de documentación falla si falta alguna.
El estado refleja la última ronda (2026-11-22/23) y las decisiones de la ronda están enlazadas desde
[ARCHITECTURE.md](../ARCHITECTURE.md).

| ADR | Título | Estado | Decisión en una línea |
|---|---|---|---|
| [0000](0000-template.md) | Plantilla | plantilla | Estructura obligatoria de un ADR. |
| [0001](0001-langgraph-over-plain-chains.md) | LangGraph en lugar de cadenas simples | Aceptada | `StateGraph` tipado con checkpointer SQLite, `interrupt()` y `Command(resume=...)`. |
| [0002](0002-policy-as-code.md) | Políticas como código | Aceptada | Catálogo, motor, `AuthorizedCall` sellada y guards deterministas; el prompt no decide. |
| [0003](0003-sqlite-and-sqlite-vec.md) | SQLite, sqlite-vec y búsqueda híbrida | Aceptada | SQLite WAL + FTS5 + sqlite-vec con RRF y fallback en Python puro. |
| [0004](0004-channel-adapter-design.md) | Adaptadores de canal y Cloud API futura | Aceptada | `ChannelPort` con simulador y webjs; Cloud API documentada como drop-in. |
| [0005](0005-packaging-strategy.md) | Estrategia de empaquetado y distribución | Aceptada | PyInstaller onedir, instaladores con SHA-256 y Compose que compila localmente. |
| [0006](0006-whatsapp-library-choice.md) | Elección de la librería no oficial de WhatsApp | Aceptada | `whatsapp-web.js` 1.34.8 aislado en el sidecar, con el riesgo de ToS explícito. |

## Cómo agregar un ADR

1. Copie `0000-template.md` al siguiente número disponible.
2. Escriba las cuatro secciones en inglés (los títulos son contrato de las pruebas; el cuerpo puede
   ser español) y actualice este índice.
3. Enlace la decisión desde `docs/ARCHITECTURE.md` si cambia la arquitectura.
