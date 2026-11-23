"""Application settings (minimal scaffold; full settings arrive in task T6)."""

from __future__ import annotations

from pathlib import Path

from platformdirs import user_data_dir
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_home() -> Path:
    """Return the per-user data directory for this application."""
    return Path(user_data_dir("agente-whatsapp-clinica"))


class Settings(BaseSettings):
    """Environment-driven settings (``CLINIC_`` prefix)."""

    model_config = SettingsConfigDict(env_prefix="CLINIC_", extra="ignore")

    home: Path = Field(default_factory=default_home, description="Data directory")
