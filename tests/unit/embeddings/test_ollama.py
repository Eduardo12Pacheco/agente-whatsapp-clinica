"""Ollama embeddings adapter: batching, retries and normalisation (D6)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest
import respx

from clinic_whatsapp_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_whatsapp_agent.application.ports import EmbeddingError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "ollama"
BASE = "http://127.0.0.1:11500"


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _embedder(**kwargs: object) -> OllamaEmbedder:
    return OllamaEmbedder(model="bge-m3", base_url=BASE, dimension=4, **kwargs)  # type: ignore[arg-type]


def _response(count: int) -> httpx.Response:
    vectors = [[float(index + 1), 1.0, 0.0, 0.0] for index in range(count)]
    return httpx.Response(200, json={"model": "bge-m3", "embeddings": vectors})


def test_identity_and_dimension() -> None:
    embedder = _embedder()
    assert embedder.embedder_id == "ollama:bge-m3"
    assert embedder.dimension == 4


@pytest.mark.asyncio
async def test_batches_of_sixteen_and_preserves_order() -> None:
    texts = [f"texto {index}" for index in range(17)]
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/api/embed").mock(side_effect=[_response(16), _response(1)])
        vectors = await _embedder().embed(texts)
    assert route.call_count == 2
    first_body = json.loads(route.calls[0].request.content)
    second_body = json.loads(route.calls[1].request.content)
    assert len(first_body["input"]) == 16
    assert len(second_body["input"]) == 1
    assert len(vectors) == 17
    for vector in vectors:
        assert math.isclose(math.sqrt(sum(value * value for value in vector)), 1.0)


@pytest.mark.asyncio
async def test_retries_on_500_then_succeeds() -> None:
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/api/embed").mock(
            side_effect=[
                httpx.Response(500, text="boom"),
                httpx.Response(200, json=_fixture("embed.json")),
            ]
        )
        vectors = await _embedder(retry_backoff=0.0).embed(["uno", "dos"])
    assert route.call_count == 2
    assert vectors[0][:2] == [0.6, 0.8]


@pytest.mark.asyncio
async def test_gives_up_after_three_attempts() -> None:
    with respx.mock(assert_all_called=True) as router:
        route = router.post(f"{BASE}/api/embed").mock(return_value=httpx.Response(503, text="down"))
        with pytest.raises(EmbeddingError):
            await _embedder(retry_backoff=0.0).embed(["uno"])
    assert route.call_count == 3


@pytest.mark.asyncio
async def test_mismatched_embedding_count_is_an_error() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.post(f"{BASE}/api/embed").mock(
            return_value=httpx.Response(
                200, json={"model": "bge-m3", "embeddings": [[1.0, 0.0, 0.0, 0.0]]}
            )
        )
        with pytest.raises(EmbeddingError, match="expected 2"):
            await _embedder().embed(["uno", "dos"])


@pytest.mark.asyncio
async def test_connection_error_is_wrapped() -> None:
    with respx.mock(assert_all_called=True) as router:
        router.post(f"{BASE}/api/embed").mock(side_effect=httpx.ConnectError("refused"))
        with pytest.raises(EmbeddingError):
            await _embedder(retry_backoff=0.0).embed(["uno"])
