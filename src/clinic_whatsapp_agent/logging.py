"""Structured logging configuration (full implementation arrives in task T6)."""

from __future__ import annotations


def configure_logging(*, level: str = "INFO", json_format: bool = False) -> None:
    """Configure logging for the application.

    The scaffold only keeps the signature and a safe stub; T6 wires structlog,
    context variables and PII redaction.
    """
    _ = (level, json_format)
