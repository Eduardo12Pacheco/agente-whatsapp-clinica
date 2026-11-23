"""PII redaction for logs, traces, audit details and API errors (D12/S26)."""

from __future__ import annotations

import re

_SK_RE = re.compile(r"sk-[A-Za-z0-9_-]{20,}")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_CEDULA_RE = re.compile(r"\b(?:0[1-9]|1\d|2[0-4]|28|30)\d{8}\b")
_MOBILE_RE = re.compile(r"(?:\+?593|\b0)\s?9\d[\s-]?\d{3}[\s-]?\d{4}")
_LANDLINE_RE = re.compile(r"\(?0([2-7])\)?[\s-]?\d{3}[\s-]?\d{4}")
_LAST_DIGITS = 3
_MASK = "***"


def _mask_phone_number(value: str) -> str:
    digits = re.sub(r"[^0-9]", "", value)
    return f"+593 {_MASK} {_MASK} {digits[-_LAST_DIGITS:]}"


def _mask_landline(match: re.Match[str]) -> str:
    digits = re.sub(r"[^0-9]", "", match.group(0))
    return f"(0{match.group(1)}) {_MASK}-{digits[-_LAST_DIGITS:]}"


def _mask_cedula(match: re.Match[str]) -> str:
    value = match.group(0)
    return f"{value[:2]}******{value[-2:]}"


def _mask_email(match: re.Match[str]) -> str:
    return f"{match.group(1)}{_MASK}@{match.group(2)}"


def redact_pii(text: str) -> str:
    """Mask cédulas, phones, emails and API keys without leaking the original."""
    redacted = _SK_RE.sub("[REDACTED_KEY]", text)
    redacted = _EMAIL_RE.sub(_mask_email, redacted)
    redacted = _MOBILE_RE.sub(lambda match: _mask_phone_number(match.group(0)), redacted)
    redacted = _LANDLINE_RE.sub(_mask_landline, redacted)
    return _CEDULA_RE.sub(_mask_cedula, redacted)


__all__ = ["redact_pii"]
