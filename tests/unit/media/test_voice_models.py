"""Checksum-verified whisper model downloads (D27)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.media import voice_models


def _downloader(content: bytes):
    def download(*, repo_id: str, revision: str, local_dir: str, allow_patterns: list[str]) -> str:
        del repo_id, revision, allow_patterns
        target = Path(local_dir)
        target.mkdir(parents=True, exist_ok=True)
        (target / "model.bin").write_bytes(content)
        (target / "config.json").write_text("{}", encoding="utf-8")
        return str(target)

    return download


def test_fetch_model_verifies_the_checksum(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    content = b"fake-model-binary"
    spec = replace(voice_models.MODEL_SPECS["tiny"], sha256=hashlib.sha256(content).hexdigest())
    monkeypatch.setitem(voice_models.MODEL_SPECS, "tiny", spec)

    destination = voice_models.fetch_model(
        "tiny", tmp_path / "whisper-tiny", downloader=_downloader(content)
    )

    assert destination == tmp_path / "whisper-tiny"
    assert (destination / "model.bin").read_bytes() == content


def test_fetch_model_deletes_a_corrupt_download(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    spec = replace(voice_models.MODEL_SPECS["tiny"], sha256="0" * 64)
    monkeypatch.setitem(voice_models.MODEL_SPECS, "tiny", spec)
    destination = tmp_path / "whisper-tiny"

    with pytest.raises(voice_models.VoiceModelChecksumError):
        voice_models.fetch_model("tiny", destination, downloader=_downloader(b"corrupt"))

    assert not destination.exists()


def test_existing_valid_model_is_reused_without_download(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    content = b"already-there"
    spec = replace(voice_models.MODEL_SPECS["tiny"], sha256=hashlib.sha256(content).hexdigest())
    monkeypatch.setitem(voice_models.MODEL_SPECS, "tiny", spec)
    destination = tmp_path / "whisper-tiny"
    destination.mkdir()
    (destination / "model.bin").write_bytes(content)

    def fail_download(**kwargs: object) -> str:
        raise AssertionError(f"download must not run: {kwargs}")

    assert voice_models.fetch_model("tiny", destination, downloader=fail_download) == destination


def test_model_status_reports_missing_and_ready(tmp_path: Path) -> None:
    assert "missing" in voice_models.model_status("tiny", tmp_path / "absent")

    ready = tmp_path / "ready"
    ready.mkdir()
    (ready / "model.bin").write_bytes(b"model")
    (ready / "config.json").write_text("{}", encoding="utf-8")
    (ready / "tokenizer.json").write_text("{}", encoding="utf-8")
    assert voice_models.model_status("tiny", ready) == "ready"
