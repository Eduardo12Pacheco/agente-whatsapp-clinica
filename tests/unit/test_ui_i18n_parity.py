"""Parity between the Python and UI copies of the WhatsApp risk text (S40/T19)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from clinic_whatsapp_agent.locale.es_EC import MSG

UI_I18N = Path(__file__).resolve().parents[2] / "ui" / "src" / "i18n" / "es-EC.ts"


def _extract(source: str, name: str) -> str:
    match = re.search(rf'^export const {name} = "([^"]*)";$', source, re.MULTILINE)
    if match is None:
        raise AssertionError(f"{name} is not a single-line quoted literal in es-EC.ts")
    return match.group(1)


@pytest.mark.unit
def test_webjs_risk_text_matches_the_python_locale() -> None:
    """The link dialog must quote the exact Python text and version (S40)."""
    if not UI_I18N.is_file():
        pytest.skip("ui/src/i18n/es-EC.ts missing")
    source = UI_I18N.read_text(encoding="utf-8")
    assert _extract(source, "webjsRiskText") == MSG.webjs_risk_text
    assert _extract(source, "webjsRiskVersion") == MSG.webjs_risk_version
