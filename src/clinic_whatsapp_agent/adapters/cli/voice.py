"""Voice model management CLI: ``clinic-wa voice fetch-model|doctor`` (D27)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import typer

from clinic_whatsapp_agent.adapters.media.faster_whisper_transcriber import (
    FasterWhisperTranscriber,
)
from clinic_whatsapp_agent.adapters.media.voice_models import (
    MODEL_SPECS,
    VoiceModelError,
    describe_spec,
    fetch_model,
    model_status,
)
from clinic_whatsapp_agent.config import Settings

__all__ = ["voice_app"]

voice_app = typer.Typer(
    name="voice",
    help="Voice notes: checksum-verified whisper models and diagnostics.",
    no_args_is_help=True,
)


def _settings(home: Path | None) -> Settings:
    return Settings(home=home) if home is not None else Settings()


@voice_app.command("fetch-model")
def fetch_voice_model(
    size: str | None = typer.Option(
        None, "--size", help="Model size: tiny, base or small (defaults to settings)."
    ),
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
) -> None:
    """Download a pinned faster-whisper model and verify its SHA-256."""
    settings = _settings(home)
    selected = size or settings.voice_model
    if selected not in MODEL_SPECS:
        typer.echo(f"unknown model size: {selected} (expected tiny, base or small)", err=True)
        raise typer.Exit(code=2)
    destination = settings.home / "models" / f"whisper-{selected}"
    try:
        path = fetch_model(selected, destination)
    except VoiceModelError as error:
        typer.echo(f"voice model download failed: {error}", err=True)
        raise typer.Exit(code=3) from error
    spec = describe_spec(selected)
    typer.echo(f"model: {path}")
    typer.echo(f"revision: {spec['revision']}")
    typer.echo(f"model.bin sha256: {spec['sha256']} (verified)")


@voice_app.command("doctor")
def voice_doctor(
    size: str | None = typer.Option(
        None, "--size", help="Model size: tiny, base or small (defaults to settings)."
    ),
    home: Path | None = typer.Option(
        None, "--home", help="Data directory (defaults to CLINIC_HOME)."
    ),
) -> None:
    """Print whether voice transcription is available and why not."""
    settings = _settings(home)
    selected = size or settings.voice_model
    destination = settings.home / "models" / f"whisper-{selected}"
    installed = importlib.util.find_spec("faster_whisper") is not None
    if not installed:
        reason = "faster-whisper not installed"
    else:
        status = model_status(selected, destination)
        reason = "ready" if status == "ready" else status
        if status != "ready":
            reason = f"model not downloaded ({destination})"
    adapter = FasterWhisperTranscriber(destination, model_size=selected)
    available = adapter.available
    typer.echo(f"faster-whisper: {'installed' if installed else 'not installed'}")
    typer.echo(f"model: {destination}")
    typer.echo(f"available: {str(available).lower()} ({reason})")
    if not available:
        typer.echo("install: uv sync --extra voice && clinic-wa voice fetch-model")
