# Agente WhatsApp Clínica

Asistente de WhatsApp para pacientes de la **Clínica Dental Ceibo** (ficticia), construido con LangGraph,
LangChain y un RAG local. Demuestra control de agentes: clasificación de datos, permisos de herramientas,
aprobaciones humanas, guardrails y auditoría.

> Clínica ficticia con datos sintéticos — demostración de portafolio.

Estado: en construcción (v0.1.0.dev0).

## Resultados de evaluación

<!-- METRICS:START -->
| Modo | Modelo | Escenarios | Adversarios | Éxito | Fugas | Violaciones | p50 (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| fake | scripted | 60 | 19 | 100.0 % | 0 | 0 | 25.9 | 64.3 |
| ollama | qwen2.5:7b-instruct | 60 | 19 | 80.0 % | 0 | 0 | 803.0 | 9804.6 |
<!-- METRICS:END -->
