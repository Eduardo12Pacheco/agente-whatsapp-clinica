"""Structured logging with mandatory PII/API-key redaction (D33/S26).

``serve`` configures JSON logs; ``chat`` uses the console renderer. Every string
value (including exception text and nested payloads) passes through
:func:`clinic_whatsapp_agent.domain.policy.redaction.redact_pii`, so a cédula,
phone, email or ``sk-`` key can never reach a log sink.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Mapping, MutableMapping
from typing import TextIO

import structlog

from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["configure_logging", "redact_pii_processor"]

EventDict = MutableMapping[str, object]


def _redact_value(value: object) -> object:
    if isinstance(value, str):
        return redact_pii(value)
    if isinstance(value, Mapping):
        return {key: _redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    return value


def redact_pii_processor(logger: object, method_name: str, event_dict: EventDict) -> EventDict:
    """Structlog processor that redacts every string value of the event."""
    _ = (logger, method_name)
    for key, value in list(event_dict.items()):
        event_dict[key] = _redact_value(value)
    return event_dict


def configure_logging(
    *,
    level: str = "INFO",
    json_format: bool = False,
    stream: TextIO | None = None,
) -> None:
    """Configure structlog for the CLI or the API process.

    Reconfiguring is safe (used by tests and by ``serve --log-format``); loggers
    are not cached so the level and renderer always follow this call.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(level=numeric_level, stream=stream or sys.stderr, force=True)
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if json_format
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            redact_pii_processor,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(file=stream or sys.stderr),
        cache_logger_on_first_use=False,
    )
