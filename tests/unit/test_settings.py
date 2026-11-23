"""Settings are the single source of configuration (D33/S76)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from clinic_whatsapp_agent.adapters.cli.docs import (
    check_settings_docs,
    render_settings_docs,
    write_settings_docs,
)
from clinic_whatsapp_agent.config import Settings, default_home


def test_defaults_follow_d33(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(Settings.model_fields):
        monkeypatch.delenv(f"CLINIC_{name.upper()}", raising=False)
    settings = Settings()
    assert settings.host == "127.0.0.1"
    assert settings.port == 21000
    assert settings.clock == "system"
    assert settings.synthetic_data is True
    assert settings.model_provider == "ollama"
    assert settings.chat_model == "qwen2.5:7b-instruct"
    assert settings.embed_provider == "ollama"
    assert settings.embed_model == "bge-m3"
    assert settings.ollama_url == "http://127.0.0.1:11434"
    assert settings.openai_model == "gpt-6-luna"
    assert settings.openai_embed_model == "text-embedding-3-small"
    assert settings.openai_base_url == "https://api.openai.com/v1"
    assert settings.rag_min_confidence == 0.35
    assert settings.rag_top_k == 5
    assert settings.agent_max_iterations == 6
    assert settings.session_idle_minutes == 30
    assert settings.lock_minutes == 15
    assert settings.approval_ttl_minutes == 15
    assert settings.flood_per_minute == 12
    assert settings.reminder_lead_hours == 24
    assert settings.reminder_channel == "auto"
    assert settings.reminder_interval_s == 30
    assert settings.webjs_enabled is False
    assert settings.webjs_sidecar_url == "http://127.0.0.1:21010"
    assert settings.voice_model == "small"
    assert settings.voice_max_seconds == 120
    assert settings.cookie_secure is False
    assert settings.log_level == "INFO"
    assert settings.log_format == "console"


def test_home_defaults_to_platformdirs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLINIC_HOME", raising=False)
    assert Settings().home == default_home()


def test_env_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("CLINIC_PORT", "21055")
    monkeypatch.setenv("CLINIC_CLOCK", "frozen")
    monkeypatch.setenv("CLINIC_MODEL_PROVIDER", "fake")
    monkeypatch.setenv("CLINIC_EMBED_PROVIDER", "fake")
    monkeypatch.setenv("CLINIC_WEBJS_ENABLED", "true")
    monkeypatch.setenv("CLINIC_LOG_FORMAT", "json")
    settings = Settings()
    assert settings.home == tmp_path / "data"
    assert settings.port == 21055
    assert settings.clock == "frozen"
    assert settings.model_provider == "fake"
    assert settings.embed_provider == "fake"
    assert settings.webjs_enabled is True
    assert settings.log_format == "json"


def test_invalid_literals_and_ranges_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINIC_CLOCK", "walls")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.delenv("CLINIC_CLOCK")
    monkeypatch.setenv("CLINIC_PORT", "70000")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.delenv("CLINIC_PORT")
    monkeypatch.setenv("CLINIC_RAG_MIN_CONFIDENCE", "2")
    with pytest.raises(ValidationError):
        Settings()


def test_secret_values_never_appear_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-" + "z" * 24
    monkeypatch.setenv("CLINIC_ADMIN_PASSWORD", secret)
    monkeypatch.setenv("CLINIC_WEBJS_SHARED_SECRET", secret)
    settings = Settings()
    assert secret not in repr(settings)
    assert settings.admin_password is not None
    assert settings.webjs_shared_secret is not None
    assert settings.admin_password.get_secret_value() == secret


def test_derived_paths_use_home(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path)
    assert settings.database_path == tmp_path / "clinic.sqlite"
    assert settings.checkpoints_path == tmp_path / "checkpoints.sqlite"
    assert settings.knowledge_public_path == tmp_path / "knowledge-public.sqlite"
    assert settings.knowledge_operator_path == tmp_path / "knowledge-operator.sqlite"
    assert settings.secrets_path == tmp_path / "secrets.json"
    assert settings.logs_dir == tmp_path / "logs"
    assert settings.eval_dir == tmp_path / "eval"
    assert settings.voice_model_dir == tmp_path / "models" / "whisper-small"


def test_settings_docs_cover_every_field(tmp_path: Path) -> None:
    rendered = render_settings_docs(Settings)
    for name in Settings.model_fields:
        assert f"CLINIC_{name.upper()}" in rendered
    assert "| Variable | Type | Default | Description |" in rendered
    assert "CLINIC_OLLAMA_URL" in rendered


def test_settings_docs_write_and_check(tmp_path: Path) -> None:
    target = tmp_path / "CONFIGURATION.md"
    assert not check_settings_docs(target)
    write_settings_docs(target)
    assert target.exists()
    assert check_settings_docs(target)
    target.write_text(target.read_text(encoding="utf-8") + "\nrogue row\n", encoding="utf-8")
    assert not check_settings_docs(target)


def test_settings_docs_default_path_is_relative() -> None:
    assert render_settings_docs(Settings).startswith("# Configuration")
