"""Deterministic hash-based embeddings for tests and offline CI (D6).

Tokens and their character trigrams are hashed into 256 buckets with a signed
contribution and the result is L2-normalised, so related words share mass and
retrieval tests remain meaningful without a model download.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from clinic_whatsapp_agent.adapters.embeddings.vectors import l2_normalise

__all__ = ["DIMENSION", "EMBEDDER_ID", "FakeEmbedder"]

EMBEDDER_ID = "fake-hash-256-v1"
DIMENSION = 256
_TOKEN_RE = re.compile(r"\w+")

_STOPWORDS = frozenset(
    {
        "a",
        "al",
        "ante",
        "antes",
        "como",
        "con",
        "contra",
        "cuando",
        "de",
        "del",
        "desde",
        "donde",
        "durante",
        "e",
        "el",
        "ellos",
        "en",
        "entre",
        "ese",
        "eso",
        "esta",
        "este",
        "esto",
        "hasta",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "muy",
        "ni",
        "no",
        "nos",
        "o",
        "otros",
        "para",
        "pero",
        "por",
        "porque",
        "que",
        "quien",
        "se",
        "si",
        "sin",
        "sobre",
        "su",
        "sus",
        "tambien",
        "todo",
        "todos",
        "un",
        "una",
        "uno",
        "y",
        "ya",
    }
)


def _normalise(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _tokens(text: str) -> list[str]:
    return [token for token in _TOKEN_RE.findall(_normalise(text)) if token not in _STOPWORDS]


def _contribution(term: str) -> tuple[int, float]:
    digest = hashlib.sha256(term.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:8], "big") % DIMENSION
    sign = 1.0 if digest[8] & 1 else -1.0
    return bucket, sign


class FakeEmbedder:
    """Deterministic 256-dimensional hash embedder."""

    @property
    def embedder_id(self) -> str:
        """Stable identity used by index metadata."""
        return EMBEDDER_ID

    @property
    def dimension(self) -> int:
        """Vector dimension."""
        return DIMENSION

    def embed_sync(self, text: str) -> list[float]:
        """Return the normalised vector of one text (pure, synchronous)."""
        vector = [0.0] * DIMENSION
        for token in _tokens(text):
            bucket, sign = _contribution(token)
            vector[bucket] += sign
            for index in range(max(0, len(token) - 2)):
                trigram_bucket, trigram_sign = _contribution(token[index : index + 3])
                vector[trigram_bucket] += 0.3 * trigram_sign
        return l2_normalise(vector)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts deterministically."""
        return [self.embed_sync(text) for text in texts]
