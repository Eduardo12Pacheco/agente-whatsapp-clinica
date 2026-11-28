"""Console stream setup for the CLI.

Windows consoles default to a legacy code page (cp1252), which cannot encode
the glyphs the chat renderer prints (for example ``⚙`` and ``→``); Rich then
raises ``UnicodeEncodeError`` and the command dies. Switching the standard
streams to UTF-8 keeps every command working on any console.
"""

from __future__ import annotations

import io
import sys


def ensure_utf8_streams() -> None:
    """Re-encode stdout and stderr as UTF-8 when they use another encoding."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if not isinstance(stream, io.TextIOWrapper):
            continue
        if (stream.encoding or "").lower().replace("_", "-") in {"utf-8", "utf8"}:
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")
