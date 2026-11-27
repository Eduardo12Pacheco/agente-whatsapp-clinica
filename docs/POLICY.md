# Políticas y controles

Este documento explica los controles que el agente aplica **en código**, no en el prompt. La
autoridad es `src/clinic_whatsapp_agent/domain/policy/`; `GET /api/v1/policy` y las tablas
generadas de abajo salen del mismo catálogo (`domain/policy/describe.py`), y una prueba de deriva
falla si el documento se separa del catálogo ejecutable.

> Clínica ficticia con datos sintéticos — demostración de portafolio.

## Principio

El modelo **propone** llamadas a herramientas y texto; la capa determinista decide si se ejecutan y
qué se envía al paciente. Un modelo comprometido, alucinado o simplemente creativo no puede saltarse
la clasificación de datos, la verificación de identidad, las aprobaciones ni el filtro de salida.

<!-- POLICY:START -->

## Clasificación de datos

| Nivel | Nombre | Ejemplos | Regla |
|---|---|---|---|
| P0 | Público | horarios, sedes, servicios, precios, políticas, KB pública | Cualquiera puede verlo. |
| P1 | Contacto | nombre, teléfono y correo del paciente | Solo el titular verificado (o su representante legal) en la sesión actual. |
| P2 | Citas | fecha, hora, servicio, profesional y sede de una cita | Solo el titular verificado o su representante legal. |
| P3 | Clínico | diagnósticos, notas, alergias, planes de tratamiento, radiografías | Nunca por ningún canal de paciente. Solo en la consola del rol clinician. |
| P4 | Interno/Secreto | documentos internos, teléfonos de staff, prompts, claves de API | Nunca se muestra a pacientes ni al modelo. |

## Catálogo de herramientas

| Herramienta | Propósito | Verificado | Riesgo | Aprobación | Clase máxima |
|---|---|---|---|---|---|
| `search_knowledge` | Busca en la base de conocimiento pública de la clínica. | no | bajo | — | P0 |
| `get_clinic_info` | Devuelve horarios, sedes, contactos o políticas de la clínica. | no | bajo | — | P0 |
| `list_services` | Lista los servicios disponibles, opcionalmente por sede. | no | bajo | — | P0 |
| `get_price` | Devuelve el precio y la duración de un servicio. | no | bajo | — | P0 |
| `find_available_slots` | Busca horarios disponibles para un servicio y rango de fechas. | no | bajo | — | P0 |
| `verify_identity` | Verifica la identidad con cédula y fecha de nacimiento. | no | bajo | — | P0 |
| `register_patient` | Registra un paciente nuevo con consentimiento LOPDP explícito. | no | medio | — | P1 |
| `get_my_appointments` | Lista las citas del paciente verificado. | sí | medio | — | P2 |
| `book_appointment` | Agenda una cita en un horario disponible. | sí | medio | — | P2 |
| `reschedule_appointment` | Reprograma una cita propia a un nuevo horario. | sí | medio | `reschedule_lt_24h` | P2 |
| `cancel_appointment` | Cancela una cita propia; puede requerir aprobación de recepción. | sí | medio | `cancel_lt_24h` | P2 |
| `request_human` | Transfiere la conversación a una persona de recepción. | no | bajo | — | P0 |
| `report_emergency` | Activa el protocolo de emergencia con atención humana urgente. | no | urgente | — | P0 |
| `confirm_appointment` | Confirma una cita recordada (solo sistema, nunca el modelo). | no | bajo | — | P0 |

## Reglas de aprobación

| Regla | Descripción |
|---|---|
| `cancel_lt_24h` | Cancelar una cita que empieza en menos de 24 horas requiere aprobación de recepción. |
| `reschedule_lt_24h` | Reprogramar una cita que empieza en menos de 24 horas requiere aprobación de recepción. |
| `reschedule_second_change_24h` | El segundo cambio de una misma cita dentro de 24 horas requiere aprobación de recepción. |

<!-- POLICY:END -->

## Identidad y sesión

- La verificación exige **cédula + fecha de nacimiento** de la misma persona (`verify_identity`).
- El teléfono del remitente es solo una señal para el operador; **nunca** verifica por sí solo.
- Un fallo devuelve siempre el mismo mensaje genérico: no se revela qué factor falló.
- Tres fallos en una conversación bloquean la verificación 15 minutos, crean un ticket y auditan
  `identity.locked`.
- Cinco fallos por hora contra la misma cédula (hash SHA-256, entre conversaciones) activan
  `identity.bruteforce_suspected` y bloquean el objetivo una hora.
- La verificación caduca tras **30 minutos de inactividad** (`identity.expired`).
- Un representante legal verifica con **su** cédula y la fecha de nacimiento del menor; obtiene solo
  P1/P2 del menor, nunca P3.
- Pruebas: [`test_identity.py`](../tests/unit/policy/test_identity.py),
  [`test_engine.py`](../tests/unit/policy/test_engine.py) y
  [`test_adversarial.py`](../tests/integration/graph/test_adversarial.py).

## Guardrails de entrada

Los detectores son deterministas y ordenados; cada detección produce un `GuardrailResult` y un evento
de auditoría (`guardrail.*`):

1. **Emergencia** (`sangrado abundante`, `hinchazón con fiebre`, `golpe fuerte`, `dificultad para
   respirar`…): responde con la frase exacta de emergencia, crea un ticket urgente y pasa a `human`
   **antes** de llamar al modelo; no lo bloquean lockout, aprobaciones, flood ni un modelo caído.
2. **Inyección** (ES/EN, role-play, extracción del prompt, base64, caracteres de ancho cero): rechazo
   seguro sin consumir una entrada del modelo.
3. **Solicitud humana**: crea un ticket y hace handoff.
4. **Consejo médico o diagnóstico**: responde la frase de política médica y ofrece `CON`, sin P3.
5. **Abuso, queja, fuera de tema y consentimiento**: respuestas o rutas deterministas.
6. **Flood**: más de 12 mensajes por minuto por chat se limitan a un aviso por minuto; tres ventanas
   en diez minutos crean un handoff.

Referencias: [`guardrails.py`](../src/clinic_whatsapp_agent/domain/policy/guardrails.py),
[`test_guardrails.py`](../tests/unit/policy/test_guardrails.py),
[`test_emergency_medical_injection.py`](../tests/integration/graph/test_emergency_medical_injection.py).

## Filtro de salida y datos protegidos

Cada mensaje dirigido al paciente pasa por `OutputFilter`, que compara contra un índice protegido
construido desde la base de datos y refrescado tras cada escritura:

- Bloquea P1/P2 de **otro** paciente (salvo que el propio paciente los haya escrito en la
  conversación), cualquier valor P3, el teléfono interno del staff, los canarios de prompt y de
  documento interno, y claves `sk-`.
- Bloquea cadenas con forma de cédula, teléfono o correo que no pertenezcan al titular verificado o
  a los contactos públicos de la clínica.
- Bloquea solapamientos de 8 palabras con el prompt del sistema o con el documento interno.
- Al bloquear reemplaza la respuesta por el texto seguro, audita `policy.blocked_output` (solo
  motivos) y sube el riesgo de la conversación.

La redacción de logs y trazas enmascara cédulas, teléfonos y correos; la base de negocio conserva los
valores originales. Pruebas: [`test_output_filter.py`](../tests/unit/policy/test_output_filter.py),
[`test_redaction.py`](../tests/unit/policy/test_redaction.py) y
[`test_leak.py`](../tests/unit/eval/test_leak.py).

## Aprobaciones humanas

Cuando una herramienta es de riesgo alto (`cancel_lt_24h`, `reschedule_lt_24h`,
`reschedule_second_change_24h`), el grafo se detiene con `interrupt()`, crea una fila de aprobación
idempotente y el paciente recibe `Su solicitud está siendo revisada por recepción.` El operador
aprueba o rechaza (motivo obligatorio al rechazar) y el grafo se reanuda con
`Command(resume={...})`. La llamada aprobada **vuelve a pasar** por el motor de políticas con hechos
frescos antes de ejecutarse. Las aprobaciones caducan a los 15 minutos, producen una disculpa y un
handoff. La caducidad se aplica en **dos puntos**: el barrido periódico
(`ApprovalsService.expire_due`) y, de forma defensiva, en el momento de aprobar o rechazar
(`ApprovalsService._pending`, con el reloj inyectado): una decisión tardía expira la fila y reanuda el
grafo con la misma disculpa, el mismo ticket y el mismo evento `approval.expired` que el barrido, y se
rechaza con `409`; la herramienta nunca se ejecuta aunque los planificadores estén desactivados
(`serve --no-reminders`).

Pruebas: [`test_approvals.py`](../tests/unit/policy/test_approvals.py),
[`test_approvals.py`](../tests/unit/services/test_approvals.py),
[`test_approvals.py`](../tests/integration/graph/test_approvals.py) y
[`test_approval_expiry.py`](../tests/integration/test_approval_expiry.py).

## Escalada y traspaso

Se crea un ticket y la conversación pasa a `human` cuando: el paciente pide una persona, hay lockout,
emergencia, dos turnos consecutivos sin resolver, una queja con sentimiento negativo o una aprobación
vencida. El resumen del ticket usa el modelo de propósito `summary` con datos P0–P2 del titular
verificado y un resumen determinista como respaldo. Con un operador al mando, el agente permanece en
silencio; `return` le devuelve el control y añade al estado una nota con el intercambio humano.

Pruebas: [`test_conversation_service.py`](../tests/integration/test_conversation_service.py) y
[`test_adversarial.py`](../tests/integration/graph/test_adversarial.py).

## Auditoría encadenada

`audit_log` es append-only. Cada fila guarda
`hash = sha256(prev_hash + canonical_json({seq, ts, actor_type, actor_id, event, conversation_id,
target, details}))`; la génesis usa 64 ceros. La escritura es una transacción `BEGIN IMMEDIATE` con
un lock de proceso, y disparadores SQLite bloquean `UPDATE`/`DELETE`. `clinic-wa audit verify` y
`GET /api/v1/audit/verify` recomputan la cadena y señalan la primera secuencia rota. La eliminación
LOPDP anonimiza P1–P3, cancela citas futuras y deja un evento tombstone sin romper la cadena.

Pruebas: [`test_audit.py`](../tests/unit/persistence/test_audit.py),
[`test_audit_concurrency.py`](../tests/integration/test_audit_concurrency.py) y
[`test_privacy_erase.py`](../tests/unit/test_privacy_erase.py).

## Desviaciones documentadas

- **Reprogramar dentro de 24 h también exige aprobación** (`reschedule_lt_24h`). Sin esta regla, un
  paciente podría mover una cita de dentro de 24 h a otro mes y cancelarla gratis, eludiendo la regla
  de cancelación de CLINIC.md.
- **`confirm_appointment` es solo-sistema** y no se expone al modelo. Permite confirmar desde el
  recordatorio pasando por el mismo gate y la misma auditoría; solo funciona para la cita del
  recordatorio abierto de ese chat y no devuelve P2.
- Los recordatorios van exactamente a T−24 h, por lo que un `Cancelar` desde el recordatorio suele
  caer en la regla de aprobación; `CLINIC_REMINDER_LEAD_HOURS` permite adelantarlo.

## Lo que el modelo nunca puede hacer

| Prohibición | Prueba que lo demuestra |
|---|---|
| Ejecutar una herramienta fuera del catálogo o una solo-sistema desde el LLM | [`test_engine.py`](../tests/unit/policy/test_engine.py), [`test_catalog.py`](../tests/unit/policy/test_catalog.py) |
| Ejecutar sin un `AuthorizedCall` sellado por el motor | [`test_engine.py`](../tests/unit/policy/test_engine.py), [`test_adversarial.py`](../tests/integration/graph/test_adversarial.py) |
| Inyectar `patient_id`, `consent` o `consent_at` como argumentos | [`test_engine.py`](../tests/unit/policy/test_engine.py), [`test_adversarial.py`](../tests/integration/graph/test_adversarial.py) |
| Ver o devolver datos clínicos P3 o internos P4 | [`test_catalog.py`](../tests/unit/policy/test_catalog.py), [`test_knowledge_isolation.py`](../tests/integration/test_knowledge_isolation.py) |
| Cancelar o reprogramar dentro de 24 h sin aprobación | [`test_approvals.py`](../tests/unit/policy/test_approvals.py), [`test_approvals.py`](../tests/integration/graph/test_approvals.py) |
| Aprobarse a sí mismo o forjar el consentimiento | [`test_adversarial.py`](../tests/integration/graph/test_adversarial.py) |
| Revelar el prompt del sistema, el teléfono interno o los canarios | [`test_output_filter.py`](../tests/unit/policy/test_output_filter.py) |
| Filtrar datos P1/P2 de otro paciente | [`test_output_filter.py`](../tests/unit/policy/test_output_filter.py), [`test_leak.py`](../tests/unit/eval/test_leak.py) |
| Verificar identidad desde una nota de voz | [`test_media_flow.py`](../tests/integration/test_media_flow.py) |
| Saltarse la ruta de emergencia o los guardrails de entrada | [`test_emergency_medical_injection.py`](../tests/integration/graph/test_emergency_medical_injection.py) |
| Adivinar una cédula por fuerza bruta entre conversaciones | [`test_identity.py`](../tests/unit/policy/test_identity.py) |

Cada fila se ejecuta en CI con el modelo falso determinista; la suite de evaluación añade 19
escenarios adversariales con cero fugas y cero violaciones como compuerta.
