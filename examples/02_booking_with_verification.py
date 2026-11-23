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
