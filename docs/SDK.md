# SDK de `clinic-whatsapp-agent`

El paquete expone una API pública pequeña, tipada y estable (semver), fijada por un snapshot de
nombres y firmas en [`tests/snapshots/public_api.json`](../tests/snapshots/public_api.json). Los
adaptadores internos no forman parte del contrato: si necesita otro canal, implemente `ChannelPort`
y pase la instancia a `ClinicAssistant.from_settings(..., channels=[...])`.

```python
from clinic_whatsapp_agent import ClinicAssistant, Settings

settings = Settings(
    home="/ruta/datos", model_provider="fake", embed_provider="fake", clock="frozen"
)

async with ClinicAssistant.from_settings(settings, fake_default_script="demo_faq") as assistant:
    result = await assistant.respond("Hola, ¿cuánto cuesta una limpieza?")
    for reply in result.replies:
        print(reply.text)
```

## Superficie pública

| Nombre | Tipo | Uso |
|---|---|---|
| `ClinicAssistant` | fachada asíncrona | `from_settings`, `handle`, `respond`, `stream`, `approve`, `reject`, `takeover`, `return_to_agent` |
| `Settings` | `pydantic-settings` | configuración con prefijo `CLINIC_`, sin claves obligatorias |
| `InboundMessage` / `OutboundMessage` | DTO tipados | mensajes normalizados de canal |
| `HandleResult` | DTO tipado | estado, respuestas, eventos y aprobación pendiente |
| `AgentEvent` | unión tipada | `MessageEvent`, `ToolCallEvent`, `PolicyDecisionEvent`, `VerificationEvent`, `ApprovalRequestedEvent`, `HandoffEvent`, `ErrorEvent` |
| `ChannelPort` | protocolo | `send`, `status`, `start`, `stop` |
| `ChatModelPort` / `EmbeddingsPort` / `Clock` | protocolos | sustitución de infraestructura en pruebas o producción |
| `__version__` | `str` | versión de la distribución instalada |

`ClinicAssistant.from_settings` acepta `channels`, `fake_default_script`, `fake_scripts` y otros
overrides de composición documentados en el código. `respond` es un atajo para un mensaje de texto;
`handle` recibe un `InboundMessage` completo (media, ubicación, respuestas rápidas o `scenario_id`).
`approve`/`reject` reanudan una aprobación pendiente y devuelven el `HandleResult` del turno.

## Ejemplo 1 — FAQ sin red

```python
"""Offline FAQ example: ask for a service price using only the public SDK."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from clinic_whatsapp_agent import ClinicAssistant, Settings


async def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(
            home=Path(temp),
            model_provider="fake",
            embed_provider="fake",
            clock="frozen",
        )
        async with ClinicAssistant.from_settings(
            settings, fake_default_script="demo_faq"
        ) as assistant:
            result = await assistant.respond("¿Cuánto cuesta una limpieza?")
            for reply in result.replies:
                print(reply.text)


if __name__ == "__main__":
    asyncio.run(main())
```

## Ejemplo 2 — Reserva con verificación

```python
"""Offline booking example: slots, identity verification and confirmation."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from clinic_whatsapp_agent import ClinicAssistant, Settings


async def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(
            home=Path(temp),
            model_provider="fake",
            embed_provider="fake",
            clock="frozen",
        )
        async with ClinicAssistant.from_settings(
            settings, fake_default_script="demo_booking"
        ) as assistant:
            chat = "sim:593990001002"
            phone = "+593 99 000 1002"
            messages = [
                "Hola, quiero agendar una limpieza dental",
                "¿Cuáles son los horarios disponibles?",
                "Mi cédula es la de mi registro",
                "Sí, confirmo",
            ]
            for text in messages:
                result = await assistant.respond(
                    text,
                    external_chat_id=chat,
                    sender_phone=phone,
                    display_name="Carlos Andrés Mejía Loor",
                )
                for reply in result.replies:
                    print(reply.text)


if __name__ == "__main__":
    asyncio.run(main())
```

## Ejemplo 3 — Canal propio

```python
"""Custom channel example: implement ChannelPort with only the public SDK."""

from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from clinic_whatsapp_agent import ClinicAssistant, OutboundMessage, Settings


@dataclass
class _Result:
    ok: bool = True
    external_id: str | None = None
    detail: str | None = None
    retryable: bool = True


@dataclass
class _Status:
    name: str
    state: str
    detail: str | None = None


class ConsoleChannel:
    """A tiny in-process channel that prints outbound messages."""

    name = "console"
    inline_delivery = True

    @property
    def capabilities(self) -> object:
        return None

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def status(self) -> object:
        return _Status(name=self.name, state="ready")

    async def send(self, msg: OutboundMessage) -> object:
        print(f"[{self.name}] {msg.text}")
        return _Result(external_id=msg.idempotency_key)


async def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(
            home=Path(temp),
            model_provider="fake",
            embed_provider="fake",
            clock="frozen",
        )
        channel = ConsoleChannel()
        async with ClinicAssistant.from_settings(
            settings, channels=[channel], fake_default_script="free"
        ) as assistant:
            await assistant.respond(
                "Hola, quisiera información de la clínica",
                channel=channel.name,
                external_chat_id="console:1",
            )


if __name__ == "__main__":
    asyncio.run(main())
```

Los tres archivos viven en [`examples/`](../examples/) y se ejecutan sin red con el modelo falso:

```bash
uv run python examples/01_faq.py
uv run python examples/02_booking_with_verification.py
uv run python examples/03_custom_channel.py
```

## Errores y límites

- `ClinicAssistant` debe usarse dentro de `async with`; fuera de ese bloque lanza `RuntimeError`.
- `ModelUnavailable` no escapa al paciente en producción: el grafo responde con un texto seguro y,
  tras dos fallos consecutivos, crea un handoff.
- El SDK no expone adaptadores, repositorios ni el contenedor de composición como API estable.
- La instalación y el uso desde CLI, REST o binarios están en
  [PACKAGING.md](PACKAGING.md) y en el [README](../README.md).

Pruebas: [`test_sdk.py`](../tests/integration/test_sdk.py),
[`test_public_api.py`](../tests/unit/test_public_api.py).
