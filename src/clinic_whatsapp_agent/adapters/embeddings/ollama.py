"""Ollama embeddings adapter (D6): batched, retried and L2-normalised."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from clinic_whatsapp_agent.adapters.embeddings.vectors import l2_normalise
from clinic_whatsapp_agent.application.ports import EmbeddingError

__all__ = ["DEFAULT_EMBED_MODEL", "OllamaEmbedder"]

DEFAULT_EMBED_MODEL = "bge-m3"
_MAX_ATTEMPTS = 3
_HTTP_BAD_REQUEST = 400
_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_SERVER_ERROR = 500


class OllamaEmbedder:
    """``EmbeddingsPort`` adapter backed by ``POST /api/embed``."""

    def __init__(  # noqa: PLR0913 - explicit adapter configuration
        self,
        *,
        model: str = DEFAULT_EMBED_MODEL,
        base_url: str = "http://127.0.0.1:11434",
        dimension: int = 1024,
        batch_size: int = 16,
        retry_backoff: float = 0.2,
        timeout_s: float = 30.0,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._dimension = dimension
        self._batch_size = max(1, batch_size)
        self._retry_backoff = retry_backoff
        self._timeout_s = timeout_s

    def __repr__(self) -> str:
        return f"OllamaEmbedder(model={self._model!r}, base_url={self._base_url!r})"

    @property
    def embedder_id(self) -> str:
        """Identity used to invalidate indexes when the model changes."""
        return f"ollama:{self._model}"

    @property
    def dimension(self) -> int:
        """Vector dimension reported by the configured model."""
        return self._dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts in batches of ``batch_size``, preserving input order."""
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(await self._embed_batch(texts[start : start + self._batch_size]))
        return vectors

    async def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        payload = {"model": self._model, "input": batch}
        last_error: Exception | None = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                    response = await client.post(f"{self._base_url}/api/embed", json=payload)
                if (
                    response.status_code == _HTTP_TOO_MANY_REQUESTS
                    or response.status_code >= _HTTP_SERVER_ERROR
                ):
                    last_error = EmbeddingError(
                        f"Ollama embeddings returned HTTP {response.status_code}"
                    )
                elif response.status_code >= _HTTP_BAD_REQUEST:
                    raise EmbeddingError(f"Ollama embeddings returned HTTP {response.status_code}")
                else:
                    return self._parse(response.json(), expected=len(batch))
            except httpx.HTTPError as exc:
                last_error = exc
            if attempt + 1 < _MAX_ATTEMPTS and self._retry_backoff > 0:
                await asyncio.sleep(self._retry_backoff * (2**attempt))
        raise EmbeddingError(
            f"Ollama embeddings failed after {_MAX_ATTEMPTS} attempts: {last_error}"
        )

    def _parse(self, payload: Any, *, expected: int) -> list[list[float]]:
        if not isinstance(payload, dict):
            raise EmbeddingError("Ollama embeddings response is not an object")
        raw = payload.get("embeddings")
        if not isinstance(raw, list) or len(raw) != expected:
            raise EmbeddingError(
                f"Ollama embeddings returned {len(raw) if isinstance(raw, list) else 'no'} "
                f"vectors, expected {expected}"
            )
        vectors: list[list[float]] = []
        for item in raw:
            if not isinstance(item, list) or not all(
                isinstance(value, (int, float)) for value in item
            ):
                raise EmbeddingError("Ollama embeddings returned a malformed vector")
            if len(item) != self._dimension:
                raise EmbeddingError(
                    f"Ollama embeddings returned dimension {len(item)}, expected {self._dimension}"
                )
            vectors.append(l2_normalise([float(value) for value in item]))
        return vectors
