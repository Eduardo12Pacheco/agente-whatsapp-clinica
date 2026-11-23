# ADR-0003: SQLite, sqlite-vec y búsqueda híbrida

## Estado

Aceptada (2026-11-22).

## Context

El producto es local-first: debe funcionar sin servidores ni cuentas, en Windows, macOS y Linux, y
caber en un solo directorio de datos. Se necesita persistencia transaccional para citas, pacientes,
conversaciones y auditoría; checkpoints del grafo; y recuperación de conocimiento con búsqueda léxica y
semántica sobre un corpus pequeño (decenas de documentos, cientos de fragmentos).

## Decision

- Persistencia de negocio con SQLAlchemy 2.0 síncrono sobre SQLite en modo WAL, con Alembic para
  migraciones y una etiqueta de clasificación P0–P4 en cada columna.
- Auditoría append-only con cadena de hashes SHA-256 y triggers que bloquean `UPDATE`/`DELETE`.
- Checkpoints del grafo en una base SQLite separada (`checkpoints.sqlite`) mediante
  `AsyncSqliteSaver`.
- Conocimiento en `knowledge-public.sqlite` y `knowledge-operator.sqlite` con FTS5
  (`unicode61 remove_diacritics 2`) y `sqlite-vec`; los vectores se guardan siempre como BLOB float32
  para permitir un fallback de coseno en Python puro cuando la extensión no se pueda cargar.
- Fusión de rankings con Reciprocal Rank Fusion (k = 60), top 5, con confianza basada en la mejor
  similitud vectorial.

## Consequences

- Positivo: cero servicios externos; copia de seguridad = copiar el directorio de datos; pruebas
  rápidas y deterministas.
- Positivo: el fallback mantiene la funcionalidad si el binario de sqlite-vec no carga (por ejemplo,
  un Python empaquetado sin `enable_load_extension`).
- Costo: SQLite es de un solo escritor; las transacciones deben ser cortas y se usa `BEGIN IMMEDIATE`
  con `busy_timeout`.
- Costo: el índice híbrido y la ingesta son código propio; se mitiga con pruebas de aislamiento,
  idempotencia y calidad de recuperación.
- Riesgo aceptado: para corpus muy grandes habría que migrar a un motor dedicado; está fuera del
  alcance de una sola clínica.

## Alternatives considered

- **PostgreSQL + pgvector**: excelente para concurrencia, pero exige un servidor y rompe local-first.
- **Chroma/FAISS embebidos**: añaden dependencias pesadas y un formato propietario; sqlite-vec reutiliza
  la misma base y mantiene el empaquetado simple.
- **Solo FTS5**: suficiente para coincidencias literales, pero falla con paráfrasis; la búsqueda híbrida
  mejora la recuperación sin costo de infraestructura.
