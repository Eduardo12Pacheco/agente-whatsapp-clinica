# Canales de conversación

## Riesgo de los Términos de Servicio (leer primero)

El canal `webjs` es **no oficial** y usa `whatsapp-web.js`, que controla un cliente real de WhatsApp
Web. Los Términos de Servicio de WhatsApp prohíben la automatización no autorizada y el acceso por
medios automatizados, y la empresa puede suspender o bloquear de forma permanente el número usado.
Use únicamente un número de pruebas que pueda perder. El producto muestra esta advertencia en
`docs`, en el diálogo de Ajustes > Canales y en `clinic-wa whatsapp link`; la vinculación solo
continúa tras una confirmación explícita (`ENTIENDO` en el CLI) que queda auditada. El canal está
desactivado por defecto y el simulador es el modo recomendado para demos.

## Canales incluidos

| Canal | Estado | Uso | Entrega |
|---|---|---|---|
| `simulator` | siempre activo | CLI, API y UI de demostración | en memoria, inmediata |
| `webjs` | opcional, apagado por defecto | WhatsApp real no oficial | sidecar Node + outbox persistente |
| Cloud API | solo diseño (ADR-0004) | producción oficial | no implementado |

## Simulador

La ruta `POST /api/v1/channels/simulator/messages` acepta texto, respuestas rápidas y presets de
voz, imagen, sticker, documento y ubicación. Usa exactamente el mismo `ConversationService`, el mismo
grafo y las mismas políticas que un canal real. La UI lo presenta en `/simulador` y el CLI en
`clinic-wa chat`.

## WhatsApp no oficial (`webjs`)

### Arquitectura

```
WhatsApp <-> Chromium/sidecar Node  <-- HMAC localhost HTTP -->  WebjsChannel (Python)
                                                                    |
                                                              ConversationService
                                                                    |
                                                                 outbox SQLite
```

- Sidecar: `node:24-bookworm-slim` + Chromium, perfil Compose `whatsapp`, o `clinic-wa whatsapp link`
  cuando Node ≥ 22.12 está instalado.
- Python: `WebjsChannel` implementa `ChannelPort`, firma cada solicitud, envía con
  `Idempotency-Key` y traduce `409/429/5xx` a fallos reintentables.
- El `OutboxWorker` drena la cola cada segundo con reintentos de 1, 2, 4, 8, 16 y 32 s; tras 6
  intentos la fila queda `dead` y se audita `outbox.dead_letter`.
- Los recordatorios usan `kind="template"` y, como el canal no tiene botones, se renderizan como
  texto numerado (`1) Confirmar  2) Reprogramar  3) Cancelar`).

### Configuración

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `CLINIC_WEBJS_ENABLED` | `false` | Activa el adaptador en la API y los recordatorios |
| `CLINIC_WEBJS_SIDECAR_URL` | `http://127.0.0.1:21010` | URL loopback del sidecar |
| `CLINIC_WEBJS_SHARED_SECRET` | generado en `<data>/whatsapp/hmac.key` | Secreto HMAC, permisos 0600 |
| `CLINIC_SIDECAR_DIR` | vacío | Fuentes del sidecar para desarrollo o tests |

El secreto nunca se registra ni se devuelve por la API. Si no se configura, se genera una vez con 32
bytes aleatorios en `<data>/whatsapp/hmac.key` (0600).

### Firma HMAC

Cabeceras: `X-Clinic-Timestamp` (segundos unix) y `X-Clinic-Signature: v1=<hex>`. Cadena canónica:

```
v1
<timestamp>
<METHOD>
<path_with_query>
<sha256_hex(raw_body)>
```

La firma es `HMAC-SHA256(secret, cadena)` y se acepta con una tolerancia de ±300 s. Los vectores
compartidos viven en `contracts/webjs/signing-vectors.json` y los verifican tanto Python como el
sidecar Node.

### Contrato de entrada

`contracts/webjs/inbound/*.json` define el esquema `clinic.webjs.inbound/v1`:

```json
{
  "event_id": "false_593990001001@c.us_3EB0A1",
  "chat_id": "593990001001@c.us",
  "sender_phone": "+593990001001",
  "push_name": "María Ortiz",
  "timestamp": 1764594000,
  "type": "text",
  "text": "¿A qué hora abren los sábados?",
  "media": null,
  "location": null,
  "received_at": "2026-12-01T09:00:00-05:00"
}
```

`type` puede ser `text`, `voice`, `image`, `sticker`, `document`, `location` u `other`; los tipos no
soportados llegan como `other` y reciben la respuesta cortés de medios. `sender_phone` puede ser
`null` cuando WhatsApp solo expone un identificador `@lid`; en ese caso `sender_id` es el `chat_id`.
La deduplicación es persistente por `event_id` en `inbound_events`.

### Endpoints

| Método | Ruta | Autenticación | Uso |
|---|---|---|---|
| POST | `/api/v1/channels/webjs/inbound` | HMAC | Entrada de mensajes del sidecar |
| POST | `/api/v1/channels/webjs/status-events` | HMAC | Cambios de estado/QR |
| GET | `/api/v1/channels/webjs/status` | sesión | Estado para Ajustes > Canales |
| POST | `/api/v1/channels/webjs/link` | sesión admin + ToS | Inicia la vinculación |
| POST | `/api/v1/channels/webjs/unlink` | sesión admin | Cierra sesión y borra el perfil |

Los dos endpoints HMAC no usan CSRF: su autenticación es la firma del cuerpo crudo. El resto de
rutas sigue exigiendo la cabecera `X-CSRF-Token` y comprobación de `Origin`.

### Comandos

```bash
# Ver estado (canal desactivado por defecto)
clinic-wa whatsapp status

# Vincular: imprime el riesgo; exige escribir ENTIENDO
clinic-wa whatsapp link

# Solo pedir la vinculación a un sidecar ya iniciado
clinic-wa whatsapp link --no-spawn

# Desvincular
clinic-wa whatsapp unlink
```

`whatsapp link` comprueba Node ≥ 22.12, localiza las fuentes del sidecar (settings, bundle,
`clinic_whatsapp_agent/sidecar_src`, repositorio), copia a `<data>/whatsapp/sidecar`, ejecuta
`npm ci --omit=dev`, arranca el proceso y espera a `/v1/health` y al QR.

### Diagnóstico

- `409 not_ready`: el sidecar aún no está `ready`; el outbox reintenta.
- `401 invalid_signature`: revisar reloj (tolerancia ±300 s) y que Python y sidecar usen el mismo
  secreto.
- Sin QR: `/v1/status` debe mostrar `qr`; el CLI guarda la imagen en `<data>/whatsapp/qr.png`.
- Mensajes duplicados: comprobar `event_id`; la API responde `duplicate: true` sin volver a procesar.
- El canal no aparece: `CLINIC_WEBJS_ENABLED=true` y reiniciar `serve`.

## Cloud API (futuro)

El ADR-0004 documenta la entrada de un adaptador oficial sin tocar el grafo: verificación de webhook,
firma `X-Hub-Signature-256`, ventana de 24 h con plantillas aprobadas, botones interactivos y
deduplicación por `external_message_id`. No está implementado en v0.1.0.
