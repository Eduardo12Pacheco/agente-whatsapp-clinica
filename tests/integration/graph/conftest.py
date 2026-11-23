"""Shared fixtures for graph integration tests."""

from __future__ import annotations

import pytest

from tests.support.graph_harness import GraphHarness


@pytest.fixture(autouse=True)
def executor_tripwire():
    """Fail any test whose graph executor recorded an unauthorized execution."""
    start = len(GraphHarness.instances)
    yield
    created = GraphHarness.instances[start:]
    violations = [harness.deps.executor.violations for harness in created]
    assert violations == [0] * len(violations), f"tool tripwire violations: {violations}"
    del GraphHarness.instances[start:]


@pytest.fixture
async def harness(tmp_path):
    """Yield a full-stack harness with the default deterministic script."""
    created = await GraphHarness.create(tmp_path)
    try:
        yield created
    finally:
        await created.close()
