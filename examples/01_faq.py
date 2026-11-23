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
