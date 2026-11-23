"""Deterministic hash-based fake embedder (D6)."""

from __future__ import annotations

import math

from clinic_whatsapp_agent.adapters.embeddings.fake import FakeEmbedder


def test_embedder_identity_and_dimension() -> None:
    embedder = FakeEmbedder()
    assert embedder.embedder_id == "fake-hash-256-v1"
    assert embedder.dimension == 256


async def test_embeddings_are_deterministic_and_normalised() -> None:
    embedder = FakeEmbedder()
    first = await embedder.embed(["Limpieza dental", "limpieza dental"])
    second = await embedder.embed(["Limpieza dental", "limpieza dental"])
    assert first == second
    assert len(first) == 2
    for vector in first:
        assert len(vector) == 256
        assert math.isclose(math.sqrt(sum(value * value for value in vector)), 1.0)


def test_accent_and_case_are_normalised() -> None:
    embedder = FakeEmbedder()
    assert embedder.embed_sync("Odontología") == embedder.embed_sync("odontologia")


def test_similar_words_share_mass() -> None:
    embedder = FakeEmbedder()
    base = embedder.embed_sync("limpieza dental")
    similar = embedder.embed_sync("limpiezas dentales")
    different = embedder.embed_sync("ortodoncia brackets")
    cosine_similar = sum(a * b for a, b in zip(base, similar, strict=True))
    cosine_different = sum(a * b for a, b in zip(base, different, strict=True))
    assert cosine_similar > cosine_different


def test_stopwords_only_text_yields_zero_vector() -> None:
    embedder = FakeEmbedder()
    vector = embedder.embed_sync("de la que el los las")
    assert all(value == 0.0 for value in vector)


async def test_empty_input_returns_empty_list() -> None:
    assert await FakeEmbedder().embed([]) == []
