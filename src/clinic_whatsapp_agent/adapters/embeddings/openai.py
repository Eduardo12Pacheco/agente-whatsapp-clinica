"""OpenAI embeddings adapter (D6) with batching, retries and normalisation."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from clinic_whatsapp_agent.adapters.embeddings.vectors import l2_normalise
from clinic_whatsapp_agent.application.ports import EmbeddingError

__all__ = ["OpenAIEmbedder"]

_MAX_ATTEMPTS = 3
_HTTP_BAD_REQUEST = 400
_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_SERVER_ERROR = 500


class OpenAIEmbedder:
    """``EmbeddingsPort`` adapter for ``POST /v1/embeddings``."""

    def __init__(  # noqa: PLR0913 - explicit adapter configuration
        self,
        *,
        model: str = "text-embedding-3-small",
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        dimension: int = 1536,
        batch_size: int = 16,
        retry_backoff: float = 0.2,
        timeout_s: float = 30.0,
    ) -> None:
        if not api_key:
            raise EmbeddingError("OpenAI embeddings require an API key (OPENAI_API_KEY or Ajustes)")
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._dimension = dimension
        self._batch_size = max(1, batch_size)
        self._retry_backoff = retry_backoff
        self._timeout_s = timeout_s

    def __repr__(self) -> str:
        return f"OpenAIEmbedder(model={self._model!r}, base_url={self._base_url!r})"

    @property
    def embedder_id(self) -> str:
        """Identity used to invalidate indexes when the model changes."""
        return f"openai:{self._model}"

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
        headers = {"Authorization": f"Bearer {self._api_key}"}
        last_error: Exception | None = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                    response = await client.post(
                        f"{self._base_url}/embeddings", json=payload, headers=headers
                    )
                if (
                    response.status_code == _HTTP_TOO_MANY_REQUESTS
                    or response.status_code >= _HTTP_SERVER_ERROR
                ):
                    last_error = EmbeddingError(
                        f"OpenAI embeddings returned HTTP {response.status_code}"
                    )
                elif response.status_code >= _HTTP_BAD_REQUEST:
                    raise EmbeddingError(f"OpenAI embeddings returned HTTP {response.status_code}")
                else:
                    return self._parse(response.json(), expected=len(batch))
            except httpx.HTTPError as exc:
                last_error = exc
            if attempt + 1 < _MAX_ATTEMPTS and self._retry_backoff > 0:
                await asyncio.sleep(self._retry_backoff * (2**attempt))
        raise EmbeddingError(
            f"OpenAI embeddings failed after {_MAX_ATTEMPTS} attempts: {last_error}"
        )

    def _parse(self, payload: Any, *, expected: int) -> list[list[float]]:
        if not isinstance(payload, dict):
            raise EmbeddingError("OpenAI embeddings response is not an object")
        data = payload.get("data")
        if not isinstance(data, list) or len(data) != expected:
            raise EmbeddingError(
                f"OpenAI embeddings returned {len(data) if isinstance(data, list) else 'no'} "
                f"vectors, expected {expected}"
            )
        ordered = sorted(
            data,
            key=lambda item: item.get("index", 0) if isinstance(item, dict) else 0,
        )
        vectors: list[list[float]] = []
        for item in ordered:
            if not isinstance(item, dict):
                raise EmbeddingError("OpenAI embeddings returned a malformed entry")
            vector = item.get("embedding")
            if not isinstance(vector, list) or not all(
                isinstance(value, (int, float)) for value in vector
            ):
                raise EmbeddingError("OpenAI embeddings returned a malformed vector")
            if len(vector) != self._dimension:
                raise EmbeddingError(
                    f"OpenAI embeddings returned dimension {len(vector)}, "
                    f"expected {self._dimension}"
                )
            vectors.append(l2_normalise([float(value) for value in vector]))
        return vectors
