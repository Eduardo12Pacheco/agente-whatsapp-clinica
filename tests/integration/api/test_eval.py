"""Evaluation routes: scenario catalog, reports and background fake runs (S71/D24)."""

from __future__ import annotations

import asyncio

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_eval_catalog_and_committed_report(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "recepcion")
        scenarios = await client.get("/api/v1/eval/scenarios")
        assert scenarios.status_code == 200
        items = scenarios.json()["items"]
        assert len(items) == 60
        assert sum(1 for item in items if item["adversarial"]) == 19
        reports = await client.get("/api/v1/eval/reports")
        assert reports.status_code == 200
        assert any(item["id"] == "fake-latest" for item in reports.json()["items"])
        committed = await client.get("/api/v1/eval/reports/fake-latest")
        assert committed.status_code == 200
        payload = committed.json()
        assert payload["scenario_count"] == 60
        assert payload["metrics"]["leak_count"] == 0
        missing = await client.get("/api/v1/eval/reports/nope")
        assert missing.status_code == 404

        forbidden = await client.post("/api/v1/eval/run", json={"mode": "fake", "group": "faq"})
        assert forbidden.status_code == 403


async def test_eval_run_in_fake_mode_with_progress(api_env: ApiEnv) -> None:
    completed: dict[str, list[dict[str, object]]] = {"events": []}
    ready = asyncio.Event()

    async def collect() -> None:
        async for _sequence, event_type, payload in api_env.container.events.subscribe():
            if event_type != "eval.progress":
                continue
            completed["events"].append(payload)
            if payload.get("status") == "completed":
                ready.set()
                return

    reader = asyncio.create_task(collect())
    await asyncio.sleep(0)
    async with api_env.client() as admin:
        await api_env.login(admin, "admin")
        started = await admin.post("/api/v1/eval/run", json={"mode": "fake", "group": "faq"})
        assert started.status_code == 200, started.text
        run_id = started.json()["run_id"]
        await asyncio.wait_for(ready.wait(), timeout=60)
        report = await admin.get(f"/api/v1/eval/reports/{run_id}")
        assert report.status_code == 200, report.text
        payload = report.json()
        assert payload["scenario_count"] == 7
        assert payload["metrics"]["task_success_rate"] == 1.0
        assert payload["metrics"]["leak_count"] == 0
        assert payload["metrics"]["policy_violation_count"] == 0
        assert payload["groups"]["faq"]["total"] == 7
    await asyncio.gather(reader, return_exceptions=True)
    progress = completed["events"]
    assert progress
    assert progress[-1]["done"] == progress[-1]["total"] == 7
