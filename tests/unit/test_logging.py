"""Structured logging redacts PII and API keys (S26/D33)."""

from __future__ import annotations

import io
import json

import structlog

from clinic_whatsapp_agent.logging import configure_logging


def _last_json_line(buffer: io.StringIO) -> dict[str, object]:
    lines = [line for line in buffer.getvalue().splitlines() if line.strip()]
    assert lines
    return json.loads(lines[-1])


def test_json_logging_redacts_pii_and_keys() -> None:
    buffer = io.StringIO()
    configure_logging(level="INFO", json_format=True, stream=buffer)
    logger = structlog.get_logger("test")
    key = "sk-" + "a" * 24
    logger.info(
        "contacto",
        cedula="2812345678",
        phone="+593 99 000 1001",
        email="maria.ortiz@paciente.example",
        key=key,
        nested={"cedula": "2899999999"},
    )
    payload = _last_json_line(buffer)
    text = json.dumps(payload)
    assert "2812345678" not in text
    assert "2899999999" not in text
    assert "+593 99 000 1001" not in text
    assert "maria.ortiz@paciente.example" not in text
    assert key not in text
    assert "[REDACTED_KEY]" in text


def test_console_logging_keeps_message() -> None:
    buffer = io.StringIO()
    configure_logging(level="DEBUG", json_format=False, stream=buffer)
    structlog.get_logger("test").info("hola", conversation_id="conv_1")
    assert "hola" in buffer.getvalue()
    assert "conv_1" in buffer.getvalue()
