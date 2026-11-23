# ADR-0002: Políticas como código, no como prompts

## Estado

Aceptada (2026-11-22).

## Context

El dominio sanitario exige que los datos P3 (clínicos) nunca salgan por un canal de pacientes, que la
identidad se verifique con dos factores y que las acciones de riesgo (por ejemplo, cancelar a menos de
24 horas) requieran aprobación humana. Un prompt puede describir estas reglas, pero no puede
garantizarlas: el modelo puede ignorarlas, alucinar argumentos o ser manipulado por inyección de
instrucciones.

## Decision

La política vive en `domain/policy/` como funciones puras y tipos:

- catálogo de herramientas (`ToolSpec`) con clase máxima de resultado, riesgo y regla de aprobación;
- `PolicyEngine.authorize(...)` que devuelve `Allow | Deny | NeedsApproval` con códigos tipados;
- `AuthorizedCall` sellada: solo el motor puede construirla, y solo el ejecutor puede consumirla;
- guardrails de entrada deterministas, filtro de salida y redacción de PII independientes del modelo;
- verificación de identidad y bloqueo por intentos como máquina de estados del dominio.

El modelo propone llamadas, pero nunca las ejecuta ni decide la autorización. Un contador de
"ejecuciones sin autorización" actúa como alarma en pruebas y evaluación.

## Consequences

- Positivo: las reglas se prueban con casos adversariales y propiedades de Hypothesis, no con
  evaluaciones probabilísticas.
- Positivo: la consola puede mostrar la decisión exacta y la auditoría registra el motivo.
- Costo: cada herramienta necesita un modelo de argumentos pydantic (`extra="forbid"`) y hechos
  cargados por la capa de aplicación antes de autorizar.
- Riesgo aceptado: la política debe mantenerse sincronizada con los documentos de negocio; las pruebas
  de consistencia de hechos y la tabla generada de políticas reducen la deriva.

## Alternatives considered

- **Reglas solo en el system prompt**: insuficiente; no es verificable y es vulnerable a inyección.
- **Framework de políticas externo (OPA/Cedar)**: potente, pero añade un servicio y un lenguaje extra
  para un catálogo pequeño; la lógica pura en Python es suficiente y testeable.
- **Validación dentro de cada handler**: dispersa las reglas y permite que una ruta nueva omita el
  control; el motor centralizado evita ese hueco.
