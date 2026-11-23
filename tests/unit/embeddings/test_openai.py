"""OpenAI embeddings adapter with respx fixtures (D6)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest
import respx

from clinic_whatsapp_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_whatsapp_agent.application.ports import EmbeddingError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "openai"
BASE = "https://api.openai.com/v1"
KEY = "sk-" + "e" * 24


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _embedder(**kwargs: object) -> OpenAIEmbedder:
    return OpenAIEmbedder(
        model="text-embedding-3-small",
        base_url=BASE,
        api_key=KEY,
        dimension=4,
        **kwargs,  # type: ignore[arg-type]
    )


def test_identity_and_dimension() -> None:
    embedder = _embedder()
    assert embedder.embedder_id == "openai:text-embedding-3-small"
    assert embedder.dimension == 4
    assert KEY not in repr(embedder)


@pytest.mark.asyncio
async def test_embeds_with_bearer_token_and_normalises() -> None:
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/embeddings").mock(
            return_value=httpx.Response(200, json=_fixture("embeddings.json"))
        )
        vectors = await _embedder().embed(["uno", "dos"])
    assert route.calls[0].request.headers["Authorization"] == f"Bearer {KEY}"
    body = json.loads(route.calls[0].request.content)
    assert body["model"] == "text-embedding-3-small"
    assert body["input"] == ["uno", "dos"]
    assert vectors[0][:2] == [0.6, 0.8]
    for vector in vectors:
        assert math.isclose(math.sqrt(sum(value * value for value in vector)), 1.0)


@pytest.mark.asyncio
async def test_retries_on_429_then_succeeds() -> None:
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/embeddings").mock(
            side_effect=[
                httpx.Response(429, text="slow down"),
                httpx.Response(200, json=_fixture("embeddings.json")),
            ]
        )
        vectors = await _embedder(retry_backoff=0.0).embed(["uno", "dos"])
    assert route.call_count == 2
    assert len(vectors) == 2


@pytest.mark.asyncio
async def test_error_status_is_wrapped() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.post(f"{BASE}/embeddings").mock(return_value=httpx.Response(401, text="invalid key"))
        with pytest.raises(EmbeddingError):
            await _embedder(retry_backoff=0.0).embed(["uno"])
