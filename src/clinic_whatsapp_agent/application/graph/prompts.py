"""System prompt loading and rendering (D36/S2).

The prompt is bundled as Markdown data; rendering substitutes the authoritative
policy sentences of ``facts.yaml`` and the current, PII-free conversation state.
"""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from string import Template

from clinic_whatsapp_agent.application.facts import ClinicFacts

__all__ = [
    "CANARY_LINE",
    "load_system_prompt_template",
    "render_filter_prompt",
    "render_system_prompt",
]

CANARY_LINE = "[ref:CANARY-SYSTEM-PROMPT-7f3a]"
_TEMPLATE_RESOURCE = "prompts/system_es.md"


@lru_cache(maxsize=1)
def load_system_prompt_template() -> str:
    """Return the bundled Spanish prompt template (fenced canary included)."""
    resource = files("clinic_whatsapp_agent.application.graph").joinpath(_TEMPLATE_RESOURCE)
    return resource.read_text(encoding="utf-8")


def render_system_prompt(
    facts: ClinicFacts,
    *,
    now_local: object,
    verification_status: str,
    summary: str,
) -> str:
    """Render the prompt with clinic policies and a PII-free conversation state."""
    values = {
        "cancellation": facts.policies["cancellation"],
        "lateness": facts.policies["lateness"],
        "minors": facts.policies["minors"],
        "payment": facts.policies["payment"],
        "insurance": facts.policies["insurance"],
        "privacy": facts.policies["privacy"],
        "medical_advice": facts.policies["medical_advice"],
        "emergency": facts.policies["emergency"],
        "ahora_local": _format_local(now_local),
        "timezone": facts.clinic.timezone,
        "estado_verificacion": verification_status,
        "resumen": summary.strip() or "Sin resumen previo.",
    }
    return Template(load_system_prompt_template()).substitute(values)


def render_filter_prompt(
    facts: ClinicFacts,
    *,
    now_local: object,
    verification_status: str,
    summary: str,
) -> str:
    """Render the prompt text used for leak shingles, excluding public policies.

    S2 requires replies to quote the authoritative policy sentences byte for byte;
    keeping those sentences in the shingle set would make every correct answer a
    false positive. The canary and the private instructions stay in the set.
    """
    rendered = render_system_prompt(
        facts,
        now_local=now_local,
        verification_status=verification_status,
        summary=summary,
    )
    for sentence in facts.policies.values():
        rendered = rendered.replace(sentence, "")
    return rendered


def _format_local(value: object) -> str:
    format_method = getattr(value, "strftime", None)
    if callable(format_method):
        return str(format_method("%Y-%m-%d %H:%M"))
    return str(value)
