"""Docker Compose bundle: services, ports, secrets and bundle builder (T22, S79)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_DIR = ROOT / "packaging" / "compose"
COMPOSE_FILE = COMPOSE_DIR / "docker-compose.yml"
ROOT_COMPOSE = ROOT / "docker-compose.yml"
INIT_SCRIPT = ROOT / "scripts" / "compose-init.sh"
BUNDLE_SCRIPT = ROOT / "scripts" / "build_compose_bundle.py"


def _compose() -> dict[str, object]:
    return yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))


def _posix_bash() -> str:
    """Return a POSIX bash for shell-syntax checks, or skip when the host has none.

    On Windows runners ``bash`` on PATH resolves to the WSL launcher in System32,
    which fails without an installed distribution, so Git for Windows' bash is used.
    """
    if sys.platform == "win32":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        candidate = Path(program_files) / "Git" / "bin" / "bash.exe"
        bash = str(candidate) if candidate.is_file() else None
    else:
        bash = shutil.which("bash")
    if bash is None:
        pytest.skip("no POSIX bash on this host (Git for Windows bash is needed on Windows)")
    return bash


def _bash_syntax_check(script: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [_posix_bash(), "-n", script.as_posix()],
        capture_output=True,
        text=True,
        check=False,
    )


def test_compose_declares_expected_services_and_ports() -> None:
    compose = _compose()
    assert compose["name"] == "agente-whatsapp-clinica"
    services = compose["services"]
    assert set(services) == {"ollama", "ollama-pull", "app", "whatsapp-sidecar"}

    app = services["app"]
    assert "127.0.0.1:${APP_PORT:-21000}:21000" in app["ports"]
    env = app["environment"]
    assert env["CLINIC_HOME"] == "/data"
    assert env["CLINIC_HOST"] == "0.0.0.0"  # noqa: S104 - container bind, not a host default
    assert env["CLINIC_OLLAMA_URL"] == "http://ollama:11434"
    assert env["CLINIC_WEBJS_SIDECAR_URL"] == "http://whatsapp-sidecar:21010"
    assert env["CLINIC_WEBJS_SHARED_SECRET"] == "${CLINIC_WEBJS_SHARED_SECRET:-}"
    assert env["CLINIC_ADMIN_PASSWORD"] == "${CLINIC_ADMIN_PASSWORD:-}"
    assert env["CLINIC_MODEL_PROVIDER"] == "${CLINIC_MODEL_PROVIDER:-ollama}"
    assert env["CLINIC_EMBED_PROVIDER"] == "${CLINIC_EMBED_PROVIDER:-ollama}"
    assert app["volumes"] == ["app-data:/data"]
    assert app["depends_on"]["ollama"]["condition"] == "service_healthy"
    assert "urllib.request.urlopen" in " ".join(app["healthcheck"]["test"])

    ollama = services["ollama"]
    assert ollama["image"] == "ollama/ollama:0.40.17"
    assert "127.0.0.1:${OLLAMA_PORT:-21001}:11434" in ollama["ports"]
    assert ollama["healthcheck"]["test"] == ["CMD", "ollama", "list"]

    pull = services["ollama-pull"]
    assert pull["depends_on"]["ollama"]["condition"] == "service_healthy"
    command = pull["command"]
    rendered = command if isinstance(command, str) else " ".join(command)
    assert "qwen2.5:7b-instruct" in rendered
    assert "bge-m3" in rendered

    sidecar = services["whatsapp-sidecar"]
    assert sidecar["profiles"] == ["whatsapp"]
    assert "127.0.0.1:${SIDECAR_PORT:-21010}:21010" in sidecar["ports"]
    assert sidecar["build"]["context"] == "${SIDECAR_BUILD_CONTEXT:-../../sidecar}"
    assert sidecar["environment"]["SIDECAR_FAKE_WA"] == "${SIDECAR_FAKE_WA:-0}"
    assert sidecar["environment"]["SIDECAR_SECRET"] == "${CLINIC_WEBJS_SHARED_SECRET:-}"


def test_root_compose_includes_the_packaged_bundle() -> None:
    assert ROOT_COMPOSE.is_file()
    root = yaml.safe_load(ROOT_COMPOSE.read_text(encoding="utf-8"))
    assert root["include"] == ["packaging/compose/docker-compose.yml"]


def test_compose_init_is_valid_shell_and_manages_secrets() -> None:
    assert INIT_SCRIPT.is_file()
    syntax = _bash_syntax_check(INIT_SCRIPT)
    assert syntax.returncode == 0, syntax.stderr
    text = INIT_SCRIPT.read_text(encoding="utf-8")
    assert "uv build --sdist --wheel" in text
    assert "CLINIC_WEBJS_SHARED_SECRET" in text
    assert "CLINIC_ADMIN_PASSWORD" in text
    assert "clinic_whatsapp_agent-" in text


def test_env_example_documents_required_variables() -> None:
    example = (COMPOSE_DIR / ".env.example").read_text(encoding="utf-8")
    for name in (
        "APP_PORT",
        "OLLAMA_PORT",
        "SIDECAR_PORT",
        "CLINIC_WEBJS_SHARED_SECRET",
        "CLINIC_ADMIN_PASSWORD",
        "SIDECAR_BUILD_CONTEXT",
    ):
        assert name in example


def test_app_dockerfile_installs_the_wheel_as_non_root() -> None:
    dockerfile = (COMPOSE_DIR / "app" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim-bookworm" in dockerfile
    assert "pip install --no-cache-dir /wheel/clinic_whatsapp_agent-*.whl" in dockerfile
    assert 'ENTRYPOINT ["clinic-wa"]' in dockerfile
    assert 'CMD ["serve", "--host", "0.0.0.0", "--port", "21000"]' in dockerfile
    assert "USER clinic" in dockerfile


def test_compose_bundle_builder_packages_runtime_files(tmp_path: Path) -> None:
    wheel = tmp_path / "clinic_whatsapp_agent-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    out = tmp_path / "bundle.zip"
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(BUNDLE_SCRIPT),
            "--wheel",
            str(wheel),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    with zipfile.ZipFile(out) as archive:
        names = set(archive.namelist())
    prefix = "agente-whatsapp-clinica-compose"
    required = {
        f"{prefix}/docker-compose.yml",
        f"{prefix}/compose-init.sh",
        f"{prefix}/app/Dockerfile",
        f"{prefix}/app/{wheel.name}",
        f"{prefix}/sidecar/Dockerfile",
        f"{prefix}/sidecar/package.json",
        f"{prefix}/sidecar/package-lock.json",
        f"{prefix}/sidecar/src/main.js",
        f"{prefix}/.env.example",
        f"{prefix}/README.txt",
    }
    assert required <= names
    assert not any("node_modules" in name for name in names)
    assert not any("/test/" in name for name in names)
    example = zipfile.ZipFile(out).read(f"{prefix}/.env.example").decode(encoding="utf-8")
    assert "SIDECAR_BUILD_CONTEXT=./sidecar" in example


def test_compose_bundle_setup_script_is_valid_shell() -> None:
    script = COMPOSE_DIR / "compose-init.sh"
    assert script.is_file()
    syntax = _bash_syntax_check(script)
    assert syntax.returncode == 0, syntax.stderr


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="asserts a POSIX 0600 mode on the generated .env, which NTFS does not enforce",
)
def test_compose_bundle_setup_script_creates_private_env(tmp_path: Path) -> None:
    script = COMPOSE_DIR / "compose-init.sh"
    assert script.is_file()
    bundle = tmp_path / "agente-whatsapp-clinica-compose"
    bundle.mkdir()
    bundled_script = bundle / script.name
    bundled_script.write_bytes(script.read_bytes())
    (bundle / ".env.example").write_text(
        "CLINIC_WEBJS_SHARED_SECRET=change-me\n"
        "CLINIC_ADMIN_PASSWORD=change-me\n"
        "SIDECAR_BUILD_CONTEXT=./sidecar\n",
        encoding="utf-8",
    )
    result = subprocess.run(  # noqa: S603
        ["bash", str(bundled_script)],  # noqa: S607
        cwd=bundle,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    env = (bundle / ".env").read_text(encoding="utf-8")
    assert "change-me" not in env
    assert "CLINIC_WEBJS_SHARED_SECRET=" in env
    assert "CLINIC_ADMIN_PASSWORD=" in env
    assert (bundle / ".env").stat().st_mode & 0o777 == 0o600
    second = subprocess.run(  # noqa: S603
        ["bash", str(bundled_script)],  # noqa: S607
        cwd=bundle,
        capture_output=True,
        text=True,
        check=False,
    )
    assert second.returncode == 0
    assert "Keeping existing" in second.stdout
    assert (bundle / ".env").read_text(encoding="utf-8") == env


def test_compose_readme_documents_loopback_and_ollama() -> None:
    readme = (COMPOSE_DIR / "README.txt").read_text(encoding="utf-8")
    assert "127.0.0.1" in readme
    assert "ollama" in readme.lower()
    assert "whatsapp" in readme.lower()
    assert "./compose-init.sh" in readme


@pytest.mark.parametrize(
    ("path", "needle"),
    [
        (ROOT / "packaging" / "compose" / "docker-compose.yml", "agente-whatsapp-clinica"),
    ],
)
def test_compose_mentions_project_name(path: Path, needle: str) -> None:
    assert needle in path.read_text(encoding="utf-8")
