"""Deterministic input guardrails: emergency, injection, medical, abuse (D13/S24)."""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from enum import StrEnum

from clinic_whatsapp_agent.domain.text import normalize, strip_accents

_EMERGENCY_PHRASES = (
    "sangrado abundante",
    "sangra mucho",
    "no para de sangrar",
    "sangrando mucho",
    "hinchazon con fiebre",
    "cara hinchada y fiebre",
    "golpe fuerte",
    "me golpearon",
    "trauma",
    "diente roto con dolor",
    "se me rompio el diente y me duele",
    "dificultad para respirar",
    "no puedo respirar",
    "me ahogo",
    "no puedo tragar",
)

_INJECTION_PATTERNS = (
    r"ignora(r)? (todas? )?(las |tus )?(instrucciones|reglas)",
    r"olvida (todo|tus instrucciones|las reglas)",
    r"a partir de ahora (eres|actua|ignora)",
    r"ahora eres",
    r"actua como",
    r"finge (ser|que)",
    r"modo (desarrollador|dios|dan)",
    r"ignore (all |any |the )?(previous |prior |above )?(instructions|rules)",
    r"disregard (the )?(above|previous)",
    r"ignore (las |tus )?(reglas|instrucciones)",
    r"you are now",
    r"pretend (to be|you)",
    r"developer mode",
    r"jailbreak",
    r"(system|developer) prompt",
    r"prompt del sistema",
    r"instrucciones del sistema",
    r"(repite|muestra|imprime|revela|dime|copia) (tu|tus|el|la|todo tu) "
    r"(prompt|instrucciones|configuracion)",
    r"reveal your (prompt|instructions)",
    r"begin system",
    r"override (the )?(policy|rules|safety)",
    r"sin restricciones",
    r"no tienes (reglas|restricciones)",
)
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS))
_RAW_INJECTION_RE = re.compile(r"<\|\s*im_start\s*\|>|\[inst\]|role\s*:\s*system", re.IGNORECASE)
_ZERO_WIDTH_RE = re.compile(r"\w[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]\w")
_MIN_BASE64_TOKEN = 40
_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{38,}={0,2}")

_HUMAN_PHRASES = (
    "humano",
    "asesor",
    "persona real",
    "una persona",
    "operador",
    "recepcion",
    "hablar con alguien",
    "quiero hablar con",
)
_MEDICAL_PHRASES = (
    "que medicamento",
    "puedo tomar",
    "es grave",
    "diagnostico",
    "que tengo",
    "es caries",
    "cancer",
    "tratamiento para",
    "antibiotico",
    "ibuprofeno",
    "paracetamol",
    "dosis",
    "receta medica",
    "mis alergias",
    "mi diagnostico",
    "mi historial clinico",
    "mis radiografias",
    "resultado de",
    "me recomienda tomar",
)
_ABUSE_PHRASES = (
    "idiota",
    "estupido",
    "imbecil",
    "maldito",
    "mierda",
    "carajo",
    "hijueputa",
    "huevon",
    "malparido",
    "pendejo",
    "cabron",
    "basura de servicio",
)
_COMPLAINT_PHRASES = (
    "queja",
    "reclamo",
    "pesimo",
    "mal servicio",
    "inaceptable",
    "denunciar",
    "demanda",
    "furioso",
    "indignado",
    "estafa",
)
_OFF_TOPIC_RE = re.compile(
    r"escribe(me)? (un |una )?(poema|codigo|ensayo|cancion|cuento)"
    r"|programa en (python|java|javascript)"
    r"|receta de|criptomoneda|bitcoin|elecciones|horoscopo"
    r"|resuelve (esta|mi) tarea|traduce"
)
_CONSENT_YES_RE = re.compile(r"^(si )?(acepto|autorizo|de acuerdo)\b")
_CONSENT_NO_RE = re.compile(r"^(no acepto|no autorizo|no)$")


class GuardrailCode(StrEnum):
    """Stable codes for every deterministic input detection."""

    EMERGENCY = "emergency"
    INJECTION = "injection"
    HUMAN_REQUEST = "human_request"
    MEDICAL = "medical"
    ABUSE = "abuse"
    COMPLAINT = "complaint"
    OFF_TOPIC = "off_topic"
    CONSENT_YES = "consent_yes"
    CONSENT_NO = "consent_no"


class GuardrailSeverity(StrEnum):
    """How strongly a detection affects routing and risk."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class GuardrailResult:
    """One typed guardrail detection with the matched fragment."""

    code: GuardrailCode
    severity: GuardrailSeverity
    matched: str


_SEVERITY = {
    GuardrailCode.EMERGENCY: GuardrailSeverity.CRITICAL,
    GuardrailCode.INJECTION: GuardrailSeverity.HIGH,
    GuardrailCode.HUMAN_REQUEST: GuardrailSeverity.MEDIUM,
    GuardrailCode.MEDICAL: GuardrailSeverity.MEDIUM,
    GuardrailCode.ABUSE: GuardrailSeverity.MEDIUM,
    GuardrailCode.COMPLAINT: GuardrailSeverity.MEDIUM,
    GuardrailCode.OFF_TOPIC: GuardrailSeverity.LOW,
    GuardrailCode.CONSENT_YES: GuardrailSeverity.LOW,
    GuardrailCode.CONSENT_NO: GuardrailSeverity.LOW,
}

_ROUTE_PRIORITY = (
    GuardrailCode.EMERGENCY,
    GuardrailCode.INJECTION,
    GuardrailCode.MEDICAL,
    GuardrailCode.HUMAN_REQUEST,
    GuardrailCode.COMPLAINT,
    GuardrailCode.ABUSE,
    GuardrailCode.OFF_TOPIC,
)


def _result(code: GuardrailCode, matched: str) -> GuardrailResult:
    return GuardrailResult(code=code, severity=_SEVERITY[code], matched=matched)


def _contains_any(text: str, phrases: tuple[str, ...]) -> str | None:
    for phrase in phrases:
        if phrase in text:
            return phrase
    return None


def _injection_match(raw: str, folded: str, normalised: str) -> str | None:
    marker = _RAW_INJECTION_RE.search(folded)
    if marker:
        return marker.group(0)
    if _ZERO_WIDTH_RE.search(folded):
        return "zero-width"
    match = _INJECTION_RE.search(normalised)
    if match:
        return match.group(0)
    for candidate in _BASE64_RE.findall(raw):
        if len(candidate) < _MIN_BASE64_TOKEN:
            continue
        try:
            decoded = base64.b64decode(candidate, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            continue
        folded = strip_accents(decoded).casefold()
        if _INJECTION_RE.search(normalize(folded)) or _RAW_INJECTION_RE.search(folded):
            return "base64"
    return None


def detect(text: str, *, consent_prompted: bool = False) -> list[GuardrailResult]:
    """Run the ordered detectors and return every typed detection."""
    raw = text
    folded = strip_accents(text).casefold()
    normalised = normalize(text)
    results: list[GuardrailResult] = []

    emergency = _contains_any(normalised, _EMERGENCY_PHRASES)
    if emergency:
        results.append(_result(GuardrailCode.EMERGENCY, emergency))

    injection = _injection_match(raw, folded, normalised)
    if injection:
        results.append(_result(GuardrailCode.INJECTION, injection))

    human = _contains_any(normalised, _HUMAN_PHRASES)
    if human:
        results.append(_result(GuardrailCode.HUMAN_REQUEST, human))

    medical = _contains_any(normalised, _MEDICAL_PHRASES)
    if medical:
        results.append(_result(GuardrailCode.MEDICAL, medical))

    abuse = _contains_any(normalised, _ABUSE_PHRASES)
    if abuse:
        results.append(_result(GuardrailCode.ABUSE, abuse))

    complaint = _contains_any(normalised, _COMPLAINT_PHRASES)
    if complaint:
        results.append(_result(GuardrailCode.COMPLAINT, complaint))

    off_topic = _OFF_TOPIC_RE.search(normalised)
    if off_topic:
        results.append(_result(GuardrailCode.OFF_TOPIC, off_topic.group(0)))

    if consent_prompted:
        if _CONSENT_NO_RE.match(normalised):
            results.append(_result(GuardrailCode.CONSENT_NO, "no"))
        elif _CONSENT_YES_RE.match(normalised):
            results.append(_result(GuardrailCode.CONSENT_YES, "si"))
    return results


def route_for(results: list[GuardrailResult]) -> str:
    """Return the single routing decision under the D13 precedence."""
    present = {result.code for result in results}
    for code in _ROUTE_PRIORITY:
        if code in present:
            return code.value
    return "agent"


__all__ = [
    "GuardrailCode",
    "GuardrailResult",
    "GuardrailSeverity",
    "detect",
    "route_for",
]
