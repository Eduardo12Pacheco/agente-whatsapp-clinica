"""PyInstaller entry point for the ``clinic-wa`` onedir bundle (D30)."""

from __future__ import annotations

import multiprocessing

from clinic_whatsapp_agent.adapters.cli.main import app

if __name__ == "__main__":
    multiprocessing.freeze_support()
    app()
