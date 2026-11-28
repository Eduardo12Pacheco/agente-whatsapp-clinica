"""Installer behaviour against local ``file://`` release assets (T21, S78)."""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INSTALL_SH = ROOT / "install.sh"
INSTALL_PS1 = ROOT / "install.ps1"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell required")

STUB_VERSION = "9.9.9"

# Release target that install.sh selects for each (uname -s, uname -m) pair it supports.
_SH_TARGETS = {
    ("Linux", "x86_64"): "linux-x64",
    ("Linux", "amd64"): "linux-x64",
    ("Darwin", "arm64"): "macos-arm64",
    ("Darwin", "aarch64"): "macos-arm64",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _host_release_target() -> str:
    key = (platform.system(), platform.machine())
    target = _SH_TARGETS.get(key)
    if target is None:
        pytest.skip(f"install.sh publishes no release asset for {key[0]}/{key[1]}")
    return target


def _make_release(tmp_path: Path, *, corrupt: bool = False) -> Path:
    release = tmp_path / "release"
    release.mkdir()
    stage = tmp_path / "stage" / "clinic-wa"
    stage.mkdir(parents=True)
    executable = stage / "clinic-wa"
    executable.write_text(
        "#!/usr/bin/env bash\n"
        f'if [ "$1" = "version" ]; then echo "clinic-wa {STUB_VERSION}"; exit 0; fi\n'
        'echo "bundle stub"\n',
        encoding="utf-8",
    )
    executable.chmod(0o755)
    archive = release / f"clinic-wa-{STUB_VERSION}-{_host_release_target()}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(stage, arcname="clinic-wa")
    checksum = "0" * 64 if corrupt else _sha256(archive)
    (release / "SHA256SUMS").write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
    return release


def _installer_env(home: Path, data_dir: Path, release: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.pop("XDG_DATA_HOME", None)
    env.update(
        {
            "HOME": str(home),
            "CLINIC_HOME": str(data_dir),
            "CLINIC_INSTALL_BASE_URL": release.as_uri(),
            "CLINIC_INSTALL_VERSION": STUB_VERSION,
        }
    )
    return env


def _run_sh(
    tmp_path: Path, *args: str, corrupt: bool = False
) -> tuple[subprocess.CompletedProcess[str], Path, Path, Path]:
    home = tmp_path / "home"
    home.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    marker = data_dir / "keep-me.txt"
    marker.write_text("data", encoding="utf-8")
    release = _make_release(tmp_path, corrupt=corrupt)
    env = _installer_env(home, data_dir, release)
    result = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "bash",
            str(INSTALL_SH),
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env=env,
    )
    return result, home, data_dir, marker


def test_install_sh_installs_launcher_and_is_idempotent(tmp_path: Path) -> None:
    result, home, _, _ = _run_sh(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    launcher = home / ".local" / "bin" / "clinic-wa"
    install_dir = home / ".local" / "share" / "clinic-wa"
    assert launcher.is_file()
    assert (install_dir / "clinic-wa").is_file()
    assert (install_dir / ".clinic-wa-version").read_text(encoding="utf-8").strip() == STUB_VERSION

    version = subprocess.run(  # noqa: S603
        [str(launcher), "version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        env={"HOME": str(home), "PATH": os.environ.get("PATH", "")},
    )
    assert version.returncode == 0
    assert f"clinic-wa {STUB_VERSION}" in version.stdout

    second = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "bash",
            str(INSTALL_SH),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env=_installer_env(home, tmp_path / "data", tmp_path / "release"),
    )
    assert second.returncode == 0, second.stdout + second.stderr
    assert (
        "ya está instalada" in second.stdout.lower() or "already installed" in second.stdout.lower()
    )


def test_install_sh_rejects_a_bad_checksum_and_installs_nothing(tmp_path: Path) -> None:
    result, home, _, _ = _run_sh(tmp_path, corrupt=True)
    assert result.returncode != 0
    assert "checksum" in (result.stdout + result.stderr).lower()
    assert not (home / ".local" / "bin" / "clinic-wa").exists()
    assert not (home / ".local" / "share" / "clinic-wa").exists()


def test_install_sh_check_only_prints_prerequisites(tmp_path: Path) -> None:
    result, home, _, _ = _run_sh(tmp_path, "--check")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "prerequisite" in (result.stdout + result.stderr).lower()
    assert not (home / ".local" / "bin" / "clinic-wa").exists()


def test_install_sh_uninstall_keeps_the_data_directory(tmp_path: Path) -> None:
    installed, home, _, marker = _run_sh(tmp_path)
    assert installed.returncode == 0, installed.stdout + installed.stderr

    result = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "bash",
            str(INSTALL_SH),
            "--uninstall",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env=_installer_env(home, tmp_path / "data", tmp_path / "release"),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (home / ".local" / "bin" / "clinic-wa").exists()
    assert not (home / ".local" / "share" / "clinic-wa").exists()
    assert marker.is_file()


def test_install_sh_help_is_available(tmp_path: Path) -> None:
    result, _, _, _ = _run_sh(tmp_path, "--help")
    assert result.returncode == 0
    assert "--check" in result.stdout
    assert "--uninstall" in result.stdout


def test_install_sh_passes_shellcheck() -> None:
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        pytest.skip("shellcheck is not installed")
    result = subprocess.run(  # noqa: S603
        [shellcheck, "--severity=warning", str(INSTALL_SH)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _pwsh_command() -> list[str]:
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        pytest.skip("PowerShell is not installed")
    probe = subprocess.run(  # noqa: S603
        [pwsh, "-NoProfile", "-Command", "$PSVersionTable.PSVersion.Major"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if probe.returncode == 0:
        return [pwsh]
    mise = shutil.which("mise")
    if mise is not None:
        pinned = subprocess.run(  # noqa: S603
            [mise, "x", "powershell@7.7.0", "--", "pwsh", "-NoProfile", "-Command", "1"],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        if pinned.returncode == 0:
            return [mise, "x", "powershell@7.7.0", "--", "pwsh"]
    pytest.skip("PowerShell is not runnable on this host")


def test_install_ps1_parses_with_powershell() -> None:
    pwsh = _pwsh_command()
    script = (
        "$errors = $null; "
        f"[System.Management.Automation.Language.Parser]::ParseFile('{INSTALL_PS1}', "
        "[ref]$null, [ref]$errors) | Out-Null; "
        "if ($errors.Count -gt 0) { $errors | Out-String | Write-Error; exit 1 }"
    )
    result = subprocess.run(  # noqa: S603
        [*pwsh, "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_install_ps1_check_runs(tmp_path: Path) -> None:
    pwsh = _pwsh_command()
    result = subprocess.run(  # noqa: S603
        [*pwsh, "-NoProfile", "-File", str(INSTALL_PS1), "-Check"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "prerequisite" in result.stdout.lower()


def _make_windows_release(tmp_path: Path, *, corrupt: bool = False) -> Path:
    release = tmp_path / "release-win"
    release.mkdir()
    stage = tmp_path / "stage-win" / "clinic-wa"
    stage.mkdir(parents=True)
    executable = stage / "clinic-wa.exe"
    executable.write_text("stub executable", encoding="utf-8")
    archive = release / f"clinic-wa-{STUB_VERSION}-windows-x64.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.write(executable, "clinic-wa/clinic-wa.exe")
    checksum = "0" * 64 if corrupt else _sha256(archive)
    (release / "SHA256SUMS").write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
    return release


def test_install_ps1_full_install_and_uninstall(tmp_path: Path) -> None:
    pwsh = _pwsh_command()
    release = _make_windows_release(tmp_path)
    install_dir = tmp_path / "win-install"
    bin_dir = tmp_path / "win-bin"
    env = os.environ.copy()
    env["CLINIC_INSTALL_ALLOW_NON_WINDOWS"] = "1"
    common = [
        *pwsh,
        "-NoProfile",
        "-File",
        str(INSTALL_PS1),
        "-NoPlatformCheck",
        "-BaseUrl",
        release.as_uri(),
        "-Version",
        STUB_VERSION,
        "-InstallDir",
        str(install_dir),
        "-BinDir",
        str(bin_dir),
    ]

    installed = subprocess.run(  # noqa: S603
        common, capture_output=True, text=True, check=False, timeout=120, env=env
    )
    assert installed.returncode == 0, installed.stdout + installed.stderr
    assert (install_dir / "clinic-wa.exe").is_file()
    assert (bin_dir / "clinic-wa.cmd").is_file()

    removed = subprocess.run(  # noqa: S603
        [*common, "-Uninstall"], capture_output=True, text=True, check=False, timeout=120, env=env
    )
    assert removed.returncode == 0, removed.stdout + removed.stderr
    assert not install_dir.exists()
    assert not (bin_dir / "clinic-wa.cmd").exists()
