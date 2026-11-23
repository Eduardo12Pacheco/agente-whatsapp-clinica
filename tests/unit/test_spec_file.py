"""Static checks for the PyInstaller spec, entry point and bundle smoke script (T21)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "packaging" / "pyinstaller" / "clinic-wa.spec"
ENTRY = ROOT / "packaging" / "pyinstaller" / "entry.py"
SMOKE = ROOT / "scripts" / "smoke_bundle.py"
MAKEFILE = ROOT / "Makefile"


def test_spec_and_entry_exist() -> None:
    assert SPEC.is_file(), "packaging/pyinstaller/clinic-wa.spec is missing"
    assert ENTRY.is_file(), "packaging/pyinstaller/entry.py is missing"
    assert SMOKE.is_file(), "scripts/smoke_bundle.py is missing"


def test_spec_is_valid_python() -> None:
    compile(SPEC.read_text(encoding="utf-8"), str(SPEC), "exec")


def test_entry_point_uses_freeze_support_and_cli() -> None:
    text = ENTRY.read_text(encoding="utf-8")
    assert "multiprocessing.freeze_support()" in text
    assert "from clinic_whatsapp_agent.adapters.cli.main import app" in text
    assert "app()" in text


def test_spec_collects_package_data_and_sqlite_vec() -> None:
    text = SPEC.read_text(encoding="utf-8")
    assert 'collect_data_files("clinic_whatsapp_agent")' in text
    assert 'collect_data_files("sqlite_vec")' in text
    assert 'collect_dynamic_libs("sqlite_vec")' in text
    assert 'collect_data_files("tzdata")' in text
    assert 'includes=["adapters/persistence/migrations/**"]' in text
    assert "include_py_files=True" in text


def test_spec_declares_hidden_imports_and_metadata() -> None:
    text = SPEC.read_text(encoding="utf-8")
    for module in (
        "langgraph",
        "langchain_core",
        "langchain_ollama",
        "langchain_openai",
        "aiosqlite",
        "sqlalchemy.dialects.sqlite",
        "uvicorn.logging",
        "argon2._ffi",
    ):
        assert module in text, f"{module} must be a hidden import"
    for package in (
        "langchain-core",
        "langgraph",
        "langgraph-checkpoint-sqlite",
        "langchain-ollama",
        "pydantic",
        "fastapi",
        "sqlalchemy",
        "alembic",
        "clinic-whatsapp-agent",
    ):
        assert f'copy_metadata("{package}")' in text, f"{package} metadata must be copied"


def test_spec_excludes_voice_and_dev_tooling() -> None:
    text = SPEC.read_text(encoding="utf-8")
    for module in ("faster_whisper", "ctranslate2", "onnxruntime", "pytest", "hypothesis"):
        assert f'"{module}"' in text, f"{module} must be excluded"


def test_spec_is_onedir_and_ships_sidecar_sources() -> None:
    text = SPEC.read_text(encoding="utf-8")
    assert "COLLECT(" in text
    assert 'name="clinic-wa"' in text
    assert 'str(ROOT / "sidecar" / "src")' in text
    assert '"sidecar/src"' in text
    assert 'str(ROOT / "sidecar" / "package.json")' in text
    assert 'str(ROOT / "sidecar" / "package-lock.json")' in text
    assert text.count('"sidecar"') >= 2


def test_makefile_has_bundle_targets() -> None:
    text = MAKEFILE.read_text(encoding="utf-8")
    assert "bundle:" in text
    assert "smoke-bundle:" in text
    assert "packaging/pyinstaller/clinic-wa.spec" in text
    assert "scripts/smoke_bundle.py" in text
