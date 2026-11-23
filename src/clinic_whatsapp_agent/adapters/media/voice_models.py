"""Checksum-verified faster-whisper model downloads (D27).

The voice extra is optional: importing this module never imports
``faster_whisper``; the heavy import only happens when the model is loaded.
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

__all__ = [
    "MODEL_SPECS",
    "VoiceModelChecksumError",
    "VoiceModelError",
    "VoiceModelSpec",
    "VoiceModelUnavailable",
    "fetch_model",
    "model_status",
    "sha256_file",
]

_ALLOW_PATTERNS = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]
_REQUIRED_FILES = ("config.json", "model.bin")


class VoiceModelError(RuntimeError):
    """Base error for the optional whisper model management."""


class VoiceModelUnavailable(VoiceModelError):
    """The voice extra or the Hugging Face client is not installed."""


class VoiceModelChecksumError(VoiceModelError):
    """A downloaded ``model.bin`` did not match its pinned SHA-256."""


@dataclass(frozen=True, slots=True)
class VoiceModelSpec:
    """Pinned model identity from D27 (revision, size and model.bin checksum)."""

    size: str
    repo_id: str
    revision: str
    model_bytes: int
    sha256: str


MODEL_SPECS: Mapping[str, VoiceModelSpec] = {
    "tiny": VoiceModelSpec(
        size="tiny",
        repo_id="Systran/faster-whisper-tiny",
        revision="d90ca5fe260221311c53c58e660288d3deb8d356",
        model_bytes=75_538_270,
        sha256="dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
    ),
    "base": VoiceModelSpec(
        size="base",
        repo_id="Systran/faster-whisper-base",
        revision="ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
        model_bytes=145_217_532,
        sha256="d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
    ),
    "small": VoiceModelSpec(
        size="small",
        repo_id="Systran/faster-whisper-small",
        revision="536b0662742c02347bc0e980a01041f333bce120",
        model_bytes=483_546_902,
        sha256="3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
    ),
}


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 of a file without loading it in memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _default_downloader() -> Callable[..., str]:
    try:
        from huggingface_hub import snapshot_download  # type: ignore[import-not-found, unused-ignore]  # noqa: PLC0415
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise VoiceModelUnavailable(
            "huggingface_hub is not installed; run `uv sync --extra voice`"
        ) from error
    return cast("Callable[..., str]", snapshot_download)


def fetch_model(
    size: str,
    destination: Path,
    *,
    downloader: Callable[..., str] | None = None,
) -> Path:
    """Download a whisper model into ``destination`` and verify its checksum.

    A valid model already present is reused (idempotent). A checksum mismatch
    removes the download and raises :class:`VoiceModelChecksumError`.
    """
    try:
        spec = MODEL_SPECS[size]
    except KeyError as error:
        raise VoiceModelError(f"unknown voice model size: {size}") from error

    target = Path(destination)
    model_file = target / "model.bin"
    if model_file.is_file() and sha256_file(model_file) == spec.sha256:
        return target

    download = downloader or _default_downloader()
    target.parent.mkdir(parents=True, exist_ok=True)
    download(
        repo_id=spec.repo_id,
        revision=spec.revision,
        local_dir=str(target),
        allow_patterns=list(_ALLOW_PATTERNS),
    )
    if not model_file.is_file():
        shutil.rmtree(target, ignore_errors=True)
        raise VoiceModelChecksumError(f"{spec.repo_id}: model.bin was not downloaded")
    actual = sha256_file(model_file)
    if actual != spec.sha256:
        shutil.rmtree(target, ignore_errors=True)
        raise VoiceModelChecksumError(
            f"{spec.repo_id}: model.bin sha256 {actual} != pinned {spec.sha256}"
        )
    return target


def model_status(size: str, model_dir: Path) -> str:
    """Return ``ready`` or a human-readable reason the model cannot be used."""
    if size not in MODEL_SPECS:
        return f"unknown model size {size!r}"
    missing = [name for name in _REQUIRED_FILES if not (model_dir / name).is_file()]
    if missing:
        return f"missing ({', '.join(missing)} not found in {model_dir})"
    return "ready"


def describe_spec(size: str) -> dict[str, Any]:
    """Return the pinned metadata as a plain mapping for CLI output and docs."""
    spec = MODEL_SPECS[size]
    return {
        "size": spec.size,
        "repo_id": spec.repo_id,
        "revision": spec.revision,
        "model_bytes": spec.model_bytes,
        "sha256": spec.sha256,
    }
