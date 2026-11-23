"""FileSecretStore: 0600 permissions, atomic replacement and redacted repr."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from clinic_whatsapp_agent.adapters.secrets import FileSecretStore


def test_set_get_has_delete_round_trip(tmp_path: Path) -> None:
    store = FileSecretStore(tmp_path / "secrets.json")

    assert store.get("openai_api_key") is None
    assert store.has("openai_api_key") is False

    store.set("openai_api_key", "sk-test-value")
    assert store.get("openai_api_key") == "sk-test-value"
    assert store.has("openai_api_key") is True

    store.set("openai_api_key", "sk-second-value")
    assert store.get("openai_api_key") == "sk-second-value"

    assert store.delete("openai_api_key") is True
    assert store.delete("openai_api_key") is False
    assert store.get("openai_api_key") is None


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes only")
def test_file_mode_is_0600_and_stays_0600_after_update(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = FileSecretStore(path)
    store.set("a", "1")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    store.set("b", "2")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_secret_values_never_appear_in_repr(tmp_path: Path) -> None:
    store = FileSecretStore(tmp_path / "secrets.json")
    store.set("openai_api_key", "sk-super-secret-value")

    assert "sk-super-secret-value" not in repr(store)
    assert "sk-super-secret-value" not in str(store)
    assert "redacted" in repr(store).lower()


def test_missing_file_is_an_empty_store(tmp_path: Path) -> None:
    store = FileSecretStore(tmp_path / "nested" / "secrets.json")
    assert store.get("anything") is None
    assert store.has("anything") is False
