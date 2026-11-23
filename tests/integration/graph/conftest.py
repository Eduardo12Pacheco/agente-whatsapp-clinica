"""Shared fixtures for graph integration tests."""

from __future__ import annotations

import pytest

from tests.support.graph_harness import GraphHarness


@pytest.fixture
async def harness(tmp_path):
    """Yield a full-stack harness with the default deterministic script."""
    created = await GraphHarness.create(tmp_path)
    try:
        yield created
    finally:
        await created.close()
