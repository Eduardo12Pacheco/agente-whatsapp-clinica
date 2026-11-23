"""``clinic-wa ui build``: build the React console from a source checkout (T16)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import typer

__all__ = ["UiBuildEnvironmentError", "build_ui", "source_root", "ui_app"]

Runner = Callable[[Sequence[str], Path], int]
Which = Callable[[str], str | None]


class UiBuildEnvironmentError(RuntimeError):
    """The source checkout or the pnpm toolchain is not available."""


def source_root() -> Path:
    """Return the repository root of a source checkout (or the working directory)."""
    candidate = Path(__file__).resolve().parents[4]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    working = Path.cwd()
    if (working / "ui").is_dir():
        return working
    return candidate


def _default_runner(command: Sequence[str], cwd: Path) -> int:
    completed = subprocess.run(  # noqa: S603 - fixed executable path from PATH, no shell
        list(command), cwd=cwd, check=False
    )
    return completed.returncode


def build_ui(root: Path, *, run: Runner = _default_runner, which: Which = shutil.which) -> int:
    """Install UI dependencies and build the SPA; return the child exit code."""
    ui_dir = root / "ui"
    if not ui_dir.is_dir():
        raise UiBuildEnvironmentError(
            f"No ui/ directory under {root}. 'clinic-wa ui build' needs a source checkout."
        )
    pnpm = which("pnpm")
    if pnpm is None:
        raise UiBuildEnvironmentError(
            "pnpm is not installed. Install pnpm 12.21.0 and run 'clinic-wa ui build' again."
        )
    install = [pnpm, "--dir", str(ui_dir), "install", "--frozen-lockfile"]
    code = run(install, root)
    if code != 0:
        return code
    return run([pnpm, "--dir", str(ui_dir), "build"], root)


ui_app = typer.Typer(
    name="ui",
    help="Build and inspect the operator console.",
    no_args_is_help=True,
)


@ui_app.command("build")
def build_command() -> None:
    """Install UI dependencies and build the static console served by ``serve``."""
    try:
        code = build_ui(source_root())
    except UiBuildEnvironmentError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=3) from error
    if code != 0:
        typer.echo(f"UI build failed with exit code {code}.", err=True)
        raise typer.Exit(code=code)
    typer.echo("UI built into src/clinic_whatsapp_agent/web/static")
