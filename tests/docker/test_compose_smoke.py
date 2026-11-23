"""Docker Compose smoke test: app, simulator message and fake sidecar (T22, S79).

Run locally after ``scripts/compose-init.sh``::

    APP_PORT=21050 OLLAMA_PORT=21051 SIDECAR_PORT=21052 uv run pytest -m docker tests/docker -q

The test never starts Ollama or pulls models: it overrides the model and
embedding providers with the deterministic fakes and removes its containers
in ``finally``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "packaging" / "compose" / "docker-compose.yml"
ENV_FILE = ROOT / "packaging" / "compose" / ".env"
APP_PORT = 21050
OLLAMA_PORT = 21051
SIDECAR_PORT = 21052

pytestmark = [pytest.mark.docker, pytest.mark.timeout(900)]


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    result = subprocess.run(
        ["docker", "info"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def _read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def _compose_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(_read_env())
    env.update(
        {
            "APP_PORT": str(APP_PORT),
            "OLLAMA_PORT": str(OLLAMA_PORT),
            "SIDECAR_PORT": str(SIDECAR_PORT),
            "CLINIC_MODEL_PROVIDER": "fake",
            "CLINIC_EMBED_PROVIDER": "fake",
            "SIDECAR_FAKE_WA": "1",
        }
    )
    return env


def _docker(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["docker", *args],  # noqa: S607
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )


def _compose(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return _docker(
        "compose",
        "-f",
        str(COMPOSE),
        "--profile",
        "whatsapp",
        *args,
        env=env,
    )


def _wait_json(url: str, *, timeout: float = 180.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            last_error = str(error)
            time.sleep(2)
    raise AssertionError(f"{url} did not become ready: {last_error}")


def _login(admin_password: str) -> tuple[str, str]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{APP_PORT}/api/v1/auth/login",
        data=json.dumps({"username": "admin", "password": admin_password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
        cookies = "; ".join(
            f"{header.split(';', 1)[0]}" for header in response.headers.get_all("Set-Cookie") or []
        )
    return payload["csrf_token"], cookies


def _post_message(csrf: str, cookies: str) -> dict[str, Any]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{APP_PORT}/api/v1/channels/simulator/messages",
        data=json.dumps(
            {
                "phone": "+593 99 000 1001",
                "name": "Paciente Demo",
                "text": "Hola, quiero una cita",
            }
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-CSRF-Token": csrf,
            "Cookie": cookies,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def _signed_status(secret: str) -> dict[str, Any]:
    timestamp = str(int(time.time()))
    body_hash = hashlib.sha256(b"").hexdigest()
    canonical = f"v1\n{timestamp}\nGET\n/v1/status\n{body_hash}"
    signature = hmac.new(
        secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    request = urllib.request.Request(
        f"http://127.0.0.1:{SIDECAR_PORT}/v1/status",
        headers={
            "X-Clinic-Timestamp": timestamp,
            "X-Clinic-Signature": f"v1={signature}",
        },
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def test_compose_smoke_builds_runs_and_tears_down() -> None:
    if not _docker_available():
        pytest.skip("Docker daemon is not available")
    if not ENV_FILE.is_file():
        pytest.skip("packaging/compose/.env is missing (run scripts/compose-init.sh)")
    if not list((COMPOSE.parent / "app").glob("clinic_whatsapp_agent-*.whl")):
        pytest.skip("compose wheel is missing (run scripts/compose-init.sh)")

    env = _compose_env()
    secret = env["CLINIC_WEBJS_SHARED_SECRET"]
    admin_password = env["CLINIC_ADMIN_PASSWORD"]
    assert secret
    assert admin_password

    try:
        config = _compose("config", "-q", env=env)
        assert config.returncode == 0, config.stdout + config.stderr

        build = _compose("build", "app", "whatsapp-sidecar", env=env)
        assert build.returncode == 0, build.stdout + build.stderr

        seed = _compose("run", "--rm", "--no-deps", "app", "seed", env=env)
        assert seed.returncode == 0, seed.stdout + seed.stderr

        up = _compose("up", "-d", "--no-deps", "app", env=env)
        assert up.returncode == 0, up.stdout + up.stderr
        health = _wait_json(f"http://127.0.0.1:{APP_PORT}/api/v1/health")
        assert health["status"] == "ok"

        csrf, cookies = _login(admin_password)
        reply = _post_message(csrf, cookies)
        assert reply["conversation_id"]
        assert reply["replies"], reply

        sidecar_up = _compose("up", "-d", "--no-deps", "whatsapp-sidecar", env=env)
        assert sidecar_up.returncode == 0, sidecar_up.stdout + sidecar_up.stderr
        _wait_json(f"http://127.0.0.1:{SIDECAR_PORT}/v1/health", timeout=120)
        status = _signed_status(secret)
        assert status["state"] in {
            "stopped",
            "starting",
            "qr",
            "authenticated",
            "ready",
            "disconnected",
        }
    finally:
        _compose("down", "-v", "--remove-orphans", env=env)
