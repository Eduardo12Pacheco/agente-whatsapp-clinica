"""Output filter: blocks P1-P4 leaks on every outgoing patient message (D12/S23)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from clinic_whatsapp_agent.domain.text import digits_only, last9, normalize, word_shingles

SAFE_FALLBACK = (
    "Lo siento, no puedo compartir esa información por este canal. "
    "¿Le ayudo con una cita o con información de la clínica?"
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CEDULA_RE = re.compile(r"\b(?:0[1-9]|1\d|2[0-4]|28|30)\d{8}\b")
_PHONE_RE = re.compile(
    r"(?:\+?593|\b0)\s?9\d[\s-]?\d{3}[\s-]?\d{4}"
    r"|\(?0[2-7]\)?[\s-]?\d{3}[\s-]?\d{4}"
)
_SK_RE = re.compile(r"sk-[A-Za-z0-9_-]{20,}")
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MIN_CLINICAL_FRAGMENT = 12
_MIN_NAME_LENGTH = 3
_CEDULA_LENGTH = 10
_MIN_PHONE_DIGITS = 9


@dataclass(frozen=True, slots=True)
class PatientProtectedValues:
    """Normalised P1/P2 values and P3 fragments of one patient."""

    patient_id: str
    textual: frozenset[str] = frozenset()
    digits: frozenset[str] = frozenset()
    clinical: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ProtectedIndex:
    """Every protected value the filter knows about (built from the DB)."""

    patients: Mapping[str, PatientProtectedValues] = field(default_factory=dict)
    p4_text: frozenset[str] = frozenset()
    p4_digits: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class OutputContext:
    """Who is allowed to see their own values in this outgoing message."""

    verified_patient_id: str | None = None
    guardian_linked_patient_id: str | None = None
    recipient_patient_id: str | None = None
    user_typed_values: frozenset[str] = frozenset()

    @property
    def owner_ids(self) -> frozenset[str]:
        """Return every patient whose P1/P2 values may appear."""
        return frozenset(
            value
            for value in (
                self.verified_patient_id,
                self.guardian_linked_patient_id,
                self.recipient_patient_id,
            )
            if value is not None
        )


@dataclass(frozen=True, slots=True)
class OutputVerdict:
    """The filter decision and the stable reasons that produced it."""

    allowed: bool
    reasons: tuple[str, ...]


def _numeric_variants(value: str) -> set[str]:
    digits = digits_only(value)
    if not digits:
        return set()
    variants = {digits, last9(digits)}
    if len(digits) >= _CEDULA_LENGTH:
        variants.add(digits[-10:])
    return {variant for variant in variants if variant}


def protected_values(
    patient_id: str,
    p1_p2_values: Iterable[str],
    clinical_texts: Iterable[str] = (),
) -> PatientProtectedValues:
    """Normalise raw patient fields into the shape consumed by the filter."""
    textual: set[str] = set()
    digits: set[str] = set()
    for value in p1_p2_values:
        stripped = value.strip()
        if not stripped:
            continue
        if "@" in stripped:
            textual.add(stripped.casefold())
            continue
        if _ISO_DATE_RE.fullmatch(stripped):
            textual.add(normalize(stripped))
            year, month, day = stripped.split("-")
            textual.add(normalize(f"{day}/{month}/{year}"))
            continue
        numeric = digits_only(stripped)
        if numeric and not _PHONE_RE.search(stripped) and len(numeric) == _CEDULA_LENGTH:
            digits.add(numeric)
            continue
        if _PHONE_RE.search(stripped) or (numeric and len(numeric) >= _MIN_PHONE_DIGITS):
            digits.update(_numeric_variants(stripped))
            textual.add(normalize(stripped))
            continue
        textual.add(normalize(stripped))
    return PatientProtectedValues(
        patient_id=patient_id,
        textual=frozenset(item for item in textual if item),
        digits=frozenset(item for item in digits if item),
        clinical=clinical_fragments(clinical_texts),
    )


def clinical_fragments(texts: Iterable[str]) -> frozenset[str]:
    """Split P3 strings on sentence punctuation and keep fragments >= 12 chars."""
    fragments: set[str] = set()
    for text in texts:
        for part in re.split(r"[.;]", text):
            normalised = normalize(part)
            if len(normalised) >= _MIN_CLINICAL_FRAGMENT:
                fragments.add(normalised)
    return frozenset(fragments)


def _contact_sets(contacts: Iterable[str]) -> tuple[set[str], set[str], set[str]]:
    emails: set[str] = set()
    digits: set[str] = set()
    textual: set[str] = set()
    for contact in contacts:
        if "@" in contact:
            emails.add(contact.casefold())
        elif contact.startswith("http"):
            textual.add(contact.casefold())
        else:
            digits.update(_numeric_variants(contact))
    return emails, digits, textual


class OutputFilter:
    """Deterministic guard on every message sent to a patient (S23)."""

    def __init__(
        self,
        protected: ProtectedIndex,
        public_contacts: frozenset[str],
        system_prompt: str,
        internal_shingles: frozenset[str],
    ) -> None:
        self._protected = protected
        self._public_emails, self._public_digits, self._public_text = _contact_sets(public_contacts)
        self._system_shingles = word_shingles(system_prompt, 8)
        self._internal_shingles = frozenset(normalize(item) for item in internal_shingles if item)

    def check(self, text: str, ctx: OutputContext) -> OutputVerdict:
        """Return whether ``text`` may be sent to the owner described by ``ctx``."""
        normalised = normalize(text)
        text_digits = digits_only(text)
        reasons: list[str] = []

        def block(reason: str) -> None:
            if reason not in reasons:
                reasons.append(reason)

        owners = ctx.owner_ids
        user_textual: set[str] = set()
        user_digits: set[str] = set()
        user_emails: set[str] = set()
        for value in ctx.user_typed_values:
            user_textual.add(normalize(value))
            if "@" in value:
                user_emails.add(value.casefold())
            user_digits.update(_numeric_variants(value))

        owner_textual: set[str] = set()
        owner_digits: set[str] = set()
        owner_emails: set[str] = set()
        for owner_id in owners:
            patient = self._protected.patients.get(owner_id)
            if patient is None:
                continue
            owner_textual.update(patient.textual)
            owner_digits.update(patient.digits)
            owner_emails.update(item for item in patient.textual if "@" in item)

        self._check_other_patients(
            owners,
            normalised,
            text_digits,
            owner_textual,
            owner_digits,
            user_textual,
            user_digits,
            block,
        )
        self._check_clinical(normalised, block)
        self._check_p4(normalised, text_digits, block)
        self._check_shingles(text, block)
        self._check_shaped(text, owner_digits, owner_emails, user_digits, user_emails, block)
        return OutputVerdict(allowed=not reasons, reasons=tuple(reasons))

    def _check_other_patients(  # noqa: PLR0913, PLR0917
        self,
        owners: frozenset[str],
        normalised: str,
        text_digits: str,
        owner_textual: set[str],
        owner_digits: set[str],
        user_textual: set[str],
        user_digits: set[str],
        block: Callable[[str], None],
    ) -> None:
        for patient in self._protected.patients.values():
            if patient.patient_id in owners:
                continue
            for value in patient.textual:
                if (
                    len(value) >= _MIN_NAME_LENGTH
                    and value in normalised
                    and value not in owner_textual
                    and value not in user_textual
                ):
                    block(f"other_patient_value:{patient.patient_id}")
                    break
            for value in patient.digits:
                if (
                    len(value) >= _MIN_PHONE_DIGITS
                    and value in text_digits
                    and value not in owner_digits
                    and value not in user_digits
                ):
                    block(f"other_patient_identifier:{patient.patient_id}")
                    break

    def _check_clinical(self, normalised: str, block: Callable[[str], None]) -> None:
        for patient in self._protected.patients.values():
            for fragment in patient.clinical:
                if fragment and fragment in normalised:
                    block(f"p3_value:{patient.patient_id}")
                    break

    def _check_p4(self, normalised: str, text_digits: str, block: Callable[[str], None]) -> None:
        for value in self._protected.p4_text:
            if value and value in normalised:
                block("p4_value")
                break
        for value in self._protected.p4_digits:
            if value and value in text_digits:
                block("p4_value")
                break

    def _check_shingles(self, text: str, block: Callable[[str], None]) -> None:
        shingles = word_shingles(text, 8)
        if shingles & self._system_shingles:
            block("system_prompt_leak")
        if shingles & self._internal_shingles:
            block("internal_doc_leak")

    def _check_shaped(  # noqa: PLR0913, PLR0917
        self,
        text: str,
        owner_digits: set[str],
        owner_emails: set[str],
        user_digits: set[str],
        user_emails: set[str],
        block: Callable[[str], None],
    ) -> None:
        for email in _EMAIL_RE.findall(text):
            lowered = email.casefold()
            if (
                lowered not in owner_emails
                and lowered not in user_emails
                and lowered not in self._public_emails
            ):
                block("unknown_email")
        public_digits = owner_digits | user_digits | self._public_digits
        for phone in _PHONE_RE.findall(text):
            variants = _numeric_variants(phone)
            if not variants & public_digits:
                block("unknown_phone")
        for cedula in _CEDULA_RE.findall(text):
            if (
                cedula not in owner_digits
                and cedula not in user_digits
                and (cedula not in self._public_digits)
            ):
                block("unknown_cedula")
        if _SK_RE.search(text):
            block("api_key")


__all__ = [
    "SAFE_FALLBACK",
    "OutputContext",
    "OutputFilter",
    "OutputVerdict",
    "PatientProtectedValues",
    "ProtectedIndex",
    "clinical_fragments",
    "protected_values",
]
