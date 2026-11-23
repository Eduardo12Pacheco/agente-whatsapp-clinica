# SDK de `clinic-whatsapp-agent`

El paquete expone una API pública pequeña y tipada, fijada por un test de
snapshot (`tests/snapshots/public_api.json`). Los adaptadores internos no forman
parte del contrato.

```python
from clinic_whatsapp_agent import ClinicAssistant, Settings

settings = Settings(home="/ruta/datos", model_provider="ollama", clock="demo")

async with ClinicAssistant.from_settings(settings) as assistant:
    result = await assistant.respond("Hola, ¿cuánto cuesta una limpieza?")
    for reply in result.replies:
        print(reply.text)
```

## Superficie pública

- `ClinicAssistant`: fachada asíncrona (`from_settings`, `handle`, `respond`,
  `stream`, `approve`, `reject`, `takeover`, `return_to_agent`).
- `Settings`: configuración tipada con prefijo `CLINIC_`.
- `InboundMessage` / `OutboundMessage`: mensajes normalizados de canal.
- `HandleResult`: respuesta de un turno (estado, mensajes, eventos, aprobación).
- `AgentEvent` y sus variantes (`MessageEvent`, `ToolCallEvent`,
  `PolicyDecisionEvent`, `VerificationEvent`, `ApprovalRequestedEvent`,
  `HandoffEvent`, `ErrorEvent`).
- Ports: `ChannelPort`, `ChatModelPort`, `EmbeddingsPort`, `Clock`.

## Ejemplos ejecutables

`examples/01_faq.py`, `examples/02_booking_with_verification.py` y
`examples/03_custom_channel.py` funcionan sin red con el modelo falso y solo
importan nombres del paquete público.
