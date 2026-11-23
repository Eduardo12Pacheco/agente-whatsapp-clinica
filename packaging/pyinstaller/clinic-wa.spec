# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir specification for ``clinic-wa`` (D30).

Build from the repository root after building the UI and syncing the build group::

    pnpm --dir ui build
    uv sync --group build --extra openai
    uv run pyinstaller packaging/pyinstaller/clinic-wa.spec \
        --noconfirm --distpath dist-bundle --workpath build/pyi
"""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

ROOT = Path(SPECPATH).resolve().parents[1]  # noqa: F821 - provided by PyInstaller

datas = []
datas += collect_data_files("clinic_whatsapp_agent")
# Alembic loads env.py and version scripts from disk, so the migration sources
# must exist as data files even though they are also compiled into the PYZ.
datas += collect_data_files(
    "clinic_whatsapp_agent",
    includes=["adapters/persistence/migrations/**"],
    include_py_files=True,
)
datas += collect_data_files("sqlite_vec")
datas += collect_data_files("tzdata")
datas += [
    (str(ROOT / "sidecar" / "src"), "sidecar/src"),
    (str(ROOT / "sidecar" / "package.json"), "sidecar"),
    (str(ROOT / "sidecar" / "package-lock.json"), "sidecar"),
]

binaries = collect_dynamic_libs("sqlite_vec")

hiddenimports = (
    collect_submodules("langgraph", on_error="ignore")
    + collect_submodules("langchain_core", on_error="ignore")
    + collect_submodules("langchain_ollama", on_error="ignore")
    + collect_submodules("langchain_openai", on_error="ignore")
    + [
        "tiktoken_ext",
        "tiktoken_ext.openai_public",
        "aiosqlite",
        "sqlalchemy.dialects.sqlite",
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "argon2._ffi",
    ]
)

datas += copy_metadata("clinic-whatsapp-agent")
datas += copy_metadata("langchain-core")
datas += copy_metadata("langgraph")
datas += copy_metadata("langgraph-checkpoint")
datas += copy_metadata("langgraph-checkpoint-sqlite")
datas += copy_metadata("langgraph-prebuilt")
datas += copy_metadata("langgraph-sdk")
datas += copy_metadata("langchain-ollama")
datas += copy_metadata("langchain-openai")
datas += copy_metadata("openai")
datas += copy_metadata("tiktoken")
datas += copy_metadata("ollama")
datas += copy_metadata("pydantic")
datas += copy_metadata("fastapi")
datas += copy_metadata("starlette")
datas += copy_metadata("uvicorn")
datas += copy_metadata("httpx")
datas += copy_metadata("typer")
datas += copy_metadata("rich")
datas += copy_metadata("sqlalchemy")
datas += copy_metadata("alembic")
datas += copy_metadata("structlog")
datas += copy_metadata("argon2-cffi")
datas += copy_metadata("pypdf")
datas += copy_metadata("sqlite-vec")
datas += copy_metadata("platformdirs")

a = Analysis(  # noqa: F821 - provided by PyInstaller
    [str(ROOT / "packaging" / "pyinstaller" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "faster_whisper",
        "ctranslate2",
        "av",
        "onnxruntime",
        "tkinter",
        "pytest",
        "hypothesis",
        "mypy",
        "ruff",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)  # noqa: F821 - provided by PyInstaller

exe = EXE(  # noqa: F821 - provided by PyInstaller
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="clinic-wa",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(  # noqa: F821 - provided by PyInstaller
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="clinic-wa",
)
