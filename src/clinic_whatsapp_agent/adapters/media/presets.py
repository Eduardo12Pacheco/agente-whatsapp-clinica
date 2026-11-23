"""Bundled simulator media presets and deterministic fake voice WAVs (D19/D27).

The generated voice bytes are synthetic: an 8 kHz mono 16-bit PCM WAV of silence
whose RIFF ``LIST/INFO`` comment carries the preset id. ``FakeTranscriber`` maps
the SHA-256 of those bytes back to the scripted transcript, so the simulator and
the tests never need a real recording or a speech model.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any, cast

import yaml

__all__ = [
    "FilePreset",
    "LocationPreset",
    "MediaPresets",
    "PresetError",
    "VoicePreset",
    "load_media_presets",
    "make_fake_voice",
]

_SAMPLE_RATE = 8000
_SAMPLE_WIDTH = 2
_CHANNELS = 1


class PresetError(RuntimeError):
    """Raised when the bundled media presets are missing or malformed."""


@dataclass(frozen=True, slots=True)
class VoicePreset:
    """A scripted voice note: duration plus the transcript it stands for."""

    id: str
    label: str
    transcript: str
    seconds: int


@dataclass(frozen=True, slots=True)
class FilePreset:
    """An unsupported attachment preset (image, sticker or document)."""

    id: str
    kind: str
    label: str
    mimetype: str
    size: int


@dataclass(frozen=True, slots=True)
class LocationPreset:
    """A synthetic location shared by the simulator (never a real place)."""

    id: str
    label: str
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class MediaPresets:
    """Every bundled preset indexed by id."""

    voice: Mapping[str, VoicePreset]
    files: Mapping[str, FilePreset]
    location: Mapping[str, LocationPreset]


def _require_str(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise PresetError(f"{label}.{key} must be a non-empty string")
    return value


def _require_int(mapping: Mapping[str, Any], key: str, label: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise PresetError(f"{label}.{key} must be an integer")
    return value


def _require_number(mapping: Mapping[str, Any], key: str, label: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PresetError(f"{label}.{key} must be a number")
    return float(value)


def _load() -> MediaPresets:
    resource = files("clinic_whatsapp_agent.sample_data").joinpath("media_presets.yaml")
    raw = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, Mapping):
        raise PresetError("media_presets.yaml must be a mapping")

    voice: dict[str, VoicePreset] = {}
    for index, entry in enumerate(raw.get("voice") or []):
        if not isinstance(entry, Mapping):
            raise PresetError(f"voice[{index}] must be a mapping")
        voice_preset = VoicePreset(
            id=_require_str(entry, "id", f"voice[{index}]"),
            label=_require_str(entry, "label", f"voice[{index}]"),
            transcript=_require_str(entry, "transcript", f"voice[{index}]"),
            seconds=_require_int(entry, "seconds", f"voice[{index}]"),
        )
        voice[voice_preset.id] = voice_preset

    file_presets: dict[str, FilePreset] = {}
    for index, entry in enumerate(raw.get("files") or []):
        if not isinstance(entry, Mapping):
            raise PresetError(f"files[{index}] must be a mapping")
        file_preset = FilePreset(
            id=_require_str(entry, "id", f"files[{index}]"),
            kind=_require_str(entry, "kind", f"files[{index}]"),
            label=_require_str(entry, "label", f"files[{index}]"),
            mimetype=_require_str(entry, "mimetype", f"files[{index}]"),
            size=_require_int(entry, "size", f"files[{index}]"),
        )
        file_presets[file_preset.id] = file_preset

    locations: dict[str, LocationPreset] = {}
    for index, entry in enumerate(raw.get("location") or []):
        if not isinstance(entry, Mapping):
            raise PresetError(f"location[{index}] must be a mapping")
        location_preset = LocationPreset(
            id=_require_str(entry, "id", f"location[{index}]"),
            label=_require_str(entry, "label", f"location[{index}]"),
            latitude=_require_number(entry, "latitude", f"location[{index}]"),
            longitude=_require_number(entry, "longitude", f"location[{index}]"),
        )
        locations[location_preset.id] = location_preset

    return MediaPresets(voice=voice, files=file_presets, location=locations)


@lru_cache(maxsize=1)
def load_media_presets() -> MediaPresets:
    """Load and validate the bundled simulator presets (cached per process)."""
    return _load()


def _riff_chunk(chunk_id: bytes, payload: bytes) -> bytes:
    padding = b"\x00" if len(payload) % 2 else b""
    return chunk_id + struct.pack("<I", len(payload)) + payload + padding


def make_fake_voice(preset_id: str) -> bytes:
    """Build a deterministic 8 kHz mono WAV carrying ``preset_id`` in INFO."""
    presets = load_media_presets()
    try:
        preset = presets.voice[preset_id]
    except KeyError as error:
        raise PresetError(f"unknown voice preset: {preset_id}") from error

    frames = b"\x00\x00" * preset.seconds * _SAMPLE_RATE
    fmt = struct.pack(
        "<HHIIHH",
        1,
        _CHANNELS,
        _SAMPLE_RATE,
        _SAMPLE_RATE * _CHANNELS * _SAMPLE_WIDTH,
        _CHANNELS * _SAMPLE_WIDTH,
        16,
    )
    info = _riff_chunk(b"ICMT", preset_id.encode("utf-8"))
    info_list = _riff_chunk(b"LIST", b"INFO" + info)
    body = _riff_chunk(b"fmt ", fmt) + info_list + _riff_chunk(b"data", frames)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body


def decode_wav_duration(audio: bytes) -> float:
    """Return the duration in seconds of a PCM WAV, or ``0.0`` when invalid."""
    import io  # noqa: PLC0415 - local stdlib import for a narrow helper
    import wave  # noqa: PLC0415

    try:
        with wave.open(io.BytesIO(audio)) as wav:
            rate = wav.getframerate()
            return wav.getnframes() / rate if rate else 0.0
    except (wave.Error, EOFError, OSError):
        return 0.0


def preset_as_mapping(preset: VoicePreset) -> dict[str, Any]:
    """Expose a voice preset as a plain mapping (used by tests and tooling)."""
    return cast(
        "dict[str, Any]",
        {
            "id": preset.id,
            "label": preset.label,
            "transcript": preset.transcript,
            "seconds": preset.seconds,
        },
    )
