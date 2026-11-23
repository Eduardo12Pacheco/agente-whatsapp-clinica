"""File-backed secret store with 0600 permissions and atomic writes (D34).

The JSON file lives in the data directory. Values are never logged, echoed by the
API or included in ``repr``; the OpenAI key is the only expected entry today.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

__all__ = ["FileSecretStore"]


class FileSecretStore:
    """A small JSON secret store usable without an OS keyring.

    New files are created with ``os.open(..., O_CREAT | O_EXCL, 0o600)`` and
    every update is written to a same-directory temporary file (also 0600)
    before ``os.replace``, so a crash cannot leave a partially written file.
    """

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        return "FileSecretStore(<redacted>)"

    @property
    def path(self) -> Path:
        """Return the store path (the contents stay private)."""
        return self._path

    def _read(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        raw: object = json.loads(self._path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}

    def _write(self, values: dict[str, Any]) -> None:
        payload = json.dumps(values, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8")
        if not self._path.exists():
            descriptor = os.open(
                self._path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            try:
                os.write(descriptor, payload)
            finally:
                os.close(descriptor)
            os.chmod(self._path, 0o600)
            return

        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{self._path.name}.", dir=self._path.parent
        )
        try:
            os.write(descriptor, payload)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.chmod(temporary, 0o600)
        os.replace(temporary, self._path)

    def get(self, name: str) -> str | None:
        """Return a secret value or ``None`` when it is not configured."""
        value = self._read().get(name)
        return value if isinstance(value, str) else None

    def set(self, name: str, value: str) -> None:
        """Create or replace one secret."""
        values = self._read()
        values[name] = value
        self._write(values)

    def delete(self, name: str) -> bool:
        """Delete one secret; return whether it existed."""
        values = self._read()
        if name not in values:
            return False
        del values[name]
        self._write(values)
        return True

    def has(self, name: str) -> bool:
        """Return whether a non-empty secret is configured."""
        return bool(self.get(name))
