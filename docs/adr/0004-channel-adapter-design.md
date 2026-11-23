# ADR-0004: Diseño de adaptadores de canal y entrada futura de la Cloud API

## Estado

Aceptada (2026-11-22). Implementada para los canales `simulator` y `webjs`; la Cloud API queda
documentada como adaptador futuro, no implementado.

## Context

El producto debe funcionar sin cuentas ni claves (simulador) y, opcionalmente, contra WhatsApp real.
El propietario eligió un adaptador no oficial (`whatsapp-web.js`) pese al riesgo de bloqueo del número.
La lógica de conversación, la política y la auditoría no deben depender del canal: un adaptador nuevo
debe poder añadirse sin tocar el grafo ni el motor de políticas.

Además, la API oficial de WhatsApp Business (Cloud API) tiene reglas propias que condicionan el
diseño: verificación de webhook, firma `X-Hub-Signature-256`, ventana de servicio de 24 horas,
plantillas aprobadas fuera de esa ventana y webhooks en los que el teléfono puede faltar cuando el
usuario usa un nombre de usuario.

## Decision

El puerto de aplicación es `ChannelPort` (`name`, `capabilities`, `send`, `status`, `start`, `stop`);
la entrada es push: el adaptador normaliza el evento y llama a
`ConversationService.handle_inbound(InboundMessage)`. Los mensajes normalizados separan
`external_chat_id`, `external_message_id`, `sender_id` (obligatorio) y `sender_phone` (opcional),
porque la Cloud API identifica al usuario con un id propio del negocio y puede omitir el teléfono.
`OutboundMessage` lleva `idempotency_key`, `kind` (`session|template`) y `quick_replies`; cada canal
declara si soporta botones, indicador de escritura, plantillas y su longitud máxima.

Adaptadores actuales:

- **Simulador**: entrega en memoria e inmediata, usado por el CLI, la API y la UI.
- **webjs**: HTTP localhost firmado con HMAC-SHA256, idempotencia y reintentos persistidos en
  `outbox`. El sidecar Node es el único que habla con `whatsapp-web.js`.

La Cloud API futura se implementaría como un tercer adaptador, sin cambios en el grafo:

1. Verificación `GET` del webhook con `hub.mode`, `hub.verify_token` y `hub.challenge`.
2. `POST` con firma `X-Hub-Signature-256: sha256=<HMAC-SHA256(app_secret, cuerpo_crudo)>`,
   comparada en tiempo constante.
3. Normalización de `entry[].changes[].value.messages[]` (`from`, `id`, `type`, `text.body`).
4. Salida `POST /{phone-number-id}/messages`; fuera de la ventana de 24 h solo se permiten
   plantillas aprobadas, por eso `OutboundMessage.kind="template"` ya existe y los recordatorios lo
   usan.
5. Botones de respuesta interactivos cuando `capabilities.quick_reply_buttons` es verdadero; en los
   canales sin botones se envían respuestas numeradas.
6. Deduplicación persistente por `external_message_id`, obligatoria porque Meta puede reintentar la
   entrega hasta 7 días.

## Consequences

- Positivo: el simulador, el CLI, la API y el sidecar comparten una sola ruta de conversación,
  auditoría y outbox; los tests no necesitan WhatsApp real.
- Positivo: añadir la Cloud API no requiere reabrir la lógica de negocio, solo implementar el puerto.
- Costo: el adaptador webjs necesita un proceso Node, Chromium y una sesión persistente; queda fuera
  de los bundles PyInstaller y se documenta como experimental.
- Riesgo aceptado: el canal no oficial puede provocar el bloqueo permanente de un número. La UI y el
  CLI exigen una confirmación explícita de los Términos de Servicio y la auditoría registra quién la
  aceptó; aun así, no se recomienda para producción.

## Alternatives considered

- **Solo simulador**: seguro y suficiente para el portafolio, pero no demuestra integración real.
- **Cloud API como único adaptador real**: es la vía oficial recomendada, pero exige cuenta de
  empresa, número dedicado y aprobación de plantillas; el propietario no dispone de ello.
- **Acoplar el grafo a `whatsapp-web.js`**: descartado; mezclaría transporte con dominio y haría
  imposible probar sin navegador.
