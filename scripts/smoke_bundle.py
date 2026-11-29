#!/usr/bin/env python3
"""Smoke-test a built ``clinic-wa`` PyInstaller onedir bundle (T21/D30).

Usage::

    uv run python scripts/smoke_bundle.py dist-bundle/clinic-wa

Each step prints ``OK <step>``; any failure prints ``FAIL <step>: ...`` and exits 1.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEP_TIMEOUT_S = 120
SERVER_TIMEOUT_S = 60
HTTP_OK = 200


def _executable(bundle: Path) -> Path:
    for name in ("clinic-wa", "clinic-wa.exe"):
        candidate = bundle / name
        if candidate.is_file():
            return candidate
    raise SystemExit(f"no clinic-wa executable found in {bundle}")


def _run(executable: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the executable path is supplied by the caller
        [str(executable), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=STEP_TIMEOUT_S,
        env=env,
    )


def _step(name: str, executable: Path, *args: str, env: dict[str, str]) -> str:
    result = _run(executable, *args, env=env)
    if result.returncode != 0:
        raise RuntimeError(
            f"{name} exited {result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    print(f"OK {name}")
    return result.stdout


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for(url: str, *, deadline_s: float = SERVER_TIMEOUT_S) -> str:
    deadline = time.monotonic() + deadline_s
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 - loopback
                if response.status == HTTP_OK:
                    return response.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError) as error:  # server not ready yet
            last_error = error
        time.sleep(0.5)
    raise RuntimeError(f"server did not become ready at {url}: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Path to the onedir bundle directory")
    args = parser.parse_args()

    bundle = args.bundle.resolve()
    executable = _executable(bundle)
    smoke_script = ROOT / "tests" / "fixtures" / "smoke.txt"
    if not smoke_script.is_file():
        print(f"FAIL smoke script: {smoke_script} is missing", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="clinic-wa-smoke-") as raw_home:
        home = Path(raw_home)
        env = os.environ.copy()
        env["CLINIC_HOME"] = str(home)
        env.pop("CLINIC_OLLAMA_URL", None)
        env.pop("OPENAI_API_KEY", None)

        try:
            version = _step("version", executable, "version", env=env).strip()
            if "clinic-wa" not in version:
                raise RuntimeError(f"unexpected version output: {version!r}")

            doctor = _step("doctor --offline", executable, "doctor", "--offline", env=env)
            if "sqlite-vec:" not in doctor:
                raise RuntimeError("doctor did not report sqlite-vec status")

            _step("seed", executable, "seed", env=env)

            chat = _step(
                "chat --model fake",
                executable,
                "chat",
                "--model",
                "fake",
                "--persona",
                "P0002",
                "--clock",
                "frozen",
                "--script",
                str(smoke_script),
                env=env,
            )
            if "Fecha y hora:" not in chat:
                raise RuntimeError("scripted chat did not print the booking confirmation")

            port = _free_port()
            server_env = env.copy()
            server_env["CLINIC_CLOCK"] = "demo"
            process = subprocess.Popen(  # noqa: S603 - the executable path is supplied by the caller
                [
                    str(executable),
                    "serve",
                    "--demo",
                    "--fake",
                    "--port",
                    str(port),
                    "--no-reminders",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=server_env,
            )
            try:
                health = _wait_for(f"http://127.0.0.1:{port}/api/v1/health")
                if '"status"' not in health and "ok" not in health.lower():
                    raise RuntimeError(f"unexpected health payload: {health[:200]}")
                index = _wait_for(f"http://127.0.0.1:{port}/")
                if '<div id="root">' not in index:
                    raise RuntimeError("served index.html does not contain the React root")
                print("OK serve --demo --fake + health + UI")
            finally:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=15)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {error}", file=sys.stderr)
            return 1

    print("All bundle smoke checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
