"""Typed application settings (D33).

Every configurable value is a field here, read from ``CLINIC_*`` environment
variables; ``docs settings`` renders the generated reference from this model and
a test fails when the committed document drifts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from platformdirs import user_data_dir
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["Settings", "default_home"]

ClockMode = Literal["system", "demo", "frozen"]
ModelProvider = Literal["ollama", "openai", "fake"]
ReminderChannel = Literal["auto", "simulator", "webjs"]
LogFormat = Literal["console", "json"]
VoiceModelSize = Literal["tiny", "base", "small"]


def default_home() -> Path:
    """Return the per-user data directory for this application."""
    return Path(user_data_dir("agente-whatsapp-clinica"))


class Settings(BaseSettings):
    """Environment-driven settings (``CLINIC_`` prefix, no ``.env`` auto-read)."""

    model_config = SettingsConfigDict(env_prefix="CLINIC_", extra="ignore", case_sensitive=False)

    # Paths and server
    home: Path = Field(
        default_factory=default_home,
        description="Data directory holding the databases, secrets and logs (CLINIC_HOME).",
    )
    host: str = Field(default="127.0.0.1", description="API bind address (loopback by default).")
    port: int = Field(default=21000, ge=1, le=65535, description="API and UI port.")
    clock: ClockMode = Field(
        default="system", description="Clock mode: system, demo (2026-12-01 09:00) or frozen."
    )
    synthetic_data: bool = Field(
        default=True, description="Accept province-28 synthetic cédulas (demo data)."
    )

    # Models
    model_provider: ModelProvider = Field(
        default="ollama", description="Chat model provider: ollama, openai or fake."
    )
    chat_model: str = Field(default="qwen2.5:7b-instruct", description="Ollama chat model tag.")
    embed_provider: ModelProvider = Field(
        default="ollama", description="Embeddings provider: ollama, openai or fake."
    )
    embed_model: str = Field(default="bge-m3", description="Ollama embeddings model tag.")
    ollama_url: str = Field(
        default="http://127.0.0.1:11434",
        description="Ollama base URL (shared dev container: 11500).",
    )
    openai_model: str = Field(default="gpt-6-luna", description="OpenAI chat model name.")
    openai_embed_model: str = Field(
        default="text-embedding-3-small", description="OpenAI embeddings model name."
    )
    openai_base_url: str = Field(
        default="https://api.openai.com/v1", description="OpenAI-compatible API base URL."
    )

    # Retrieval and agent loop
    rag_min_confidence: float = Field(
        default=0.35, ge=0.0, le=1.0, description="Minimum retrieval confidence (0-1)."
    )
    rag_top_k: int = Field(default=5, ge=1, le=20, description="Final retrieved chunks per query.")
    agent_max_iterations: int = Field(
        default=6, ge=1, le=20, description="Maximum agent/tool iterations per turn."
    )

    # Identity, approvals and abuse controls
    session_idle_minutes: int = Field(
        default=30, ge=1, description="Verification/session inactivity expiry in minutes."
    )
    lock_minutes: int = Field(
        default=15, ge=1, description="Identity lockout duration after failed attempts."
    )
    approval_ttl_minutes: int = Field(
        default=15, ge=1, description="Pending approval expiry in minutes."
    )
    flood_per_minute: int = Field(
        default=12, ge=1, description="Inbound messages per minute before throttling."
    )

    # Reminders
    reminder_lead_hours: int = Field(
        default=24, ge=1, le=168, description="Hours before the appointment to send the reminder."
    )
    reminder_channel: ReminderChannel = Field(
        default="auto", description="Reminder channel: auto, simulator or webjs."
    )
    reminder_interval_s: int = Field(
        default=30, ge=1, description="Reminder scheduler scan interval in seconds."
    )

    # WhatsApp (unofficial webjs channel)
    webjs_enabled: bool = Field(
        default=False, description="Enable the unofficial whatsapp-web.js channel."
    )
    webjs_sidecar_url: str = Field(
        default="http://127.0.0.1:21010", description="Node sidecar base URL."
    )
    webjs_shared_secret: SecretStr | None = Field(
        default=None, description="HMAC shared secret for the sidecar (secret)."
    )
    sidecar_dir: Path | None = Field(
        default=None, description="Path to sidecar sources for development or tests."
    )

    # Voice notes
    voice_model: VoiceModelSize = Field(default="small", description="faster-whisper model size.")
    voice_max_seconds: int = Field(
        default=120, ge=1, description="Maximum accepted voice-note duration in seconds."
    )

    # Accounts, cookies and logging
    admin_password: SecretStr | None = Field(
        default=None, description="First-run admin password when no users exist (secret)."
    )
    cookie_secure: bool = Field(
        default=False, description="Mark the session cookie Secure (enable behind HTTPS)."
    )
    log_level: str = Field(default="INFO", description="Log level (DEBUG, INFO, WARNING...).")
    log_format: LogFormat = Field(
        default="console", description="Log renderer: console (pretty) or json."
    )

    # Derived paths
    @property
    def database_path(self) -> Path:
        """Business SQLite database."""
        return self.home / "clinic.sqlite"

    @property
    def checkpoints_path(self) -> Path:
        """LangGraph checkpointer database."""
        return self.home / "checkpoints.sqlite"

    @property
    def knowledge_public_path(self) -> Path:
        """Patient-facing knowledge index."""
        return self.home / "knowledge-public.sqlite"

    @property
    def knowledge_operator_path(self) -> Path:
        """Operator knowledge index (public + internal documents)."""
        return self.home / "knowledge-operator.sqlite"

    @property
    def secrets_path(self) -> Path:
        """0600 JSON secret store."""
        return self.home / "secrets.json"

    @property
    def webjs_hmac_key_path(self) -> Path:
        """0600 HMAC key generated for the sidecar."""
        return self.home / "whatsapp" / "hmac.key"

    @property
    def whatsapp_session_dir(self) -> Path:
        """WhatsApp session directory (LocalAuth)."""
        return self.home / "whatsapp" / "session"

    @property
    def logs_dir(self) -> Path:
        """Log directory."""
        return self.home / "logs"

    @property
    def eval_dir(self) -> Path:
        """Evaluation reports directory."""
        return self.home / "eval"

    @property
    def voice_model_dir(self) -> Path:
        """Downloaded faster-whisper model directory."""
        return self.home / "models" / f"whisper-{self.voice_model}"
