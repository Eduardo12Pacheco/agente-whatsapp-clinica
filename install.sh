#!/usr/bin/env bash
# User-local installer for the clinic-wa release bundles (S78, T21).
#
#   bash install.sh --check
#   bash install.sh
#   bash install.sh --uninstall
#
# Environment overrides: CLINIC_INSTALL_BASE_URL, CLINIC_INSTALL_VERSION,
# CLINIC_INSTALL_DIR, CLINIC_INSTALL_BIN_DIR.
set -euo pipefail

VERSION="${CLINIC_INSTALL_VERSION:-0.1.0}"
VERSION="${VERSION#v}"
INSTALL_DIR="${CLINIC_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/clinic-wa}"
BIN_DIR="${CLINIC_INSTALL_BIN_DIR:-$HOME/.local/bin}"

usage() {
    cat <<'EOF'
Usage: install.sh [--check | --uninstall | --help]

  --check       Verify prerequisites and print the detected bundle; install nothing.
  --uninstall   Remove the installed bundle and launcher (the data directory is kept).
  --help        Show this help.

Environment:
  CLINIC_INSTALL_VERSION    Release version to install (default: 0.1.0).
  CLINIC_INSTALL_BASE_URL   Release download base (default: the GitHub release).
  CLINIC_INSTALL_DIR        Bundle directory (default: ~/.local/share/clinic-wa).
  CLINIC_INSTALL_BIN_DIR    Launcher directory (default: ~/.local/bin).
  CLINIC_HOME               Data directory (never touched by --uninstall).
EOF
}

fail() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

usage_error() {
    printf 'error: %s\n' "$*" >&2
    printf 'Run install.sh --help for usage.\n' >&2
    exit 2
}

require_tool() {
    command -v "$1" >/dev/null 2>&1 || fail "missing prerequisite: $1"
}

sha256_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        fail "missing prerequisite: sha256sum or shasum"
    fi
}

detect_target() {
    local system machine
    system="$(uname -s)"
    machine="$(uname -m)"
    case "$system/$machine" in
        Linux/x86_64 | Linux/amd64)
            TARGET="linux-x64"
            ARCHIVE="clinic-wa-${VERSION}-linux-x64.tar.gz"
            ;;
        Darwin/arm64 | Darwin/aarch64)
            TARGET="macos-arm64"
            ARCHIVE="clinic-wa-${VERSION}-macos-arm64.tar.gz"
            ;;
        *)
            fail "unsupported platform: $system $machine (supported: Linux x86_64, macOS arm64)"
            ;;
    esac
}

download() {
    local url="$1" dest="$2"
    case "$url" in
        file://*)
            cp "${url#file://}" "$dest"
            ;;
        *)
            if command -v curl >/dev/null 2>&1; then
                curl -fsSL "$url" -o "$dest"
            elif command -v wget >/dev/null 2>&1; then
                wget -qO "$dest" "$url"
            else
                fail "missing prerequisite: curl or wget"
            fi
            ;;
    esac
}

ensure_launcher() {
    mkdir -p "$BIN_DIR"
    ln -sfn "$INSTALL_DIR/clinic-wa" "$BIN_DIR/clinic-wa"
}

check_prerequisites() {
    printf 'Prerequisites:\n'
    detect_target
    printf '  platform: supported (%s)\n' "$TARGET"
    for tool in tar awk uname; do
        require_tool "$tool"
        printf '  %s: found\n' "$tool"
    done
    if command -v sha256sum >/dev/null 2>&1 || command -v shasum >/dev/null 2>&1; then
        printf '  sha256: found\n'
    else
        fail "missing prerequisite: sha256sum or shasum"
    fi
    case "$BASE_URL" in
        file://*) command -v cp >/dev/null 2>&1 || fail "missing prerequisite: cp" ;;
        *)
            if command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1; then
                printf '  downloader: found\n'
            else
                fail "missing prerequisite: curl or wget"
            fi
            ;;
    esac
    printf 'Prerequisites OK. Run install.sh without --check to install %s.\n' "$ARCHIVE"
}

uninstall() {
    if [ -e "$BIN_DIR/clinic-wa" ] || [ -L "$BIN_DIR/clinic-wa" ]; then
        rm -f "$BIN_DIR/clinic-wa"
        printf 'Removed launcher %s\n' "$BIN_DIR/clinic-wa"
    fi
    if [ -d "$INSTALL_DIR" ]; then
        rm -rf "$INSTALL_DIR"
        printf 'Removed bundle %s\n' "$INSTALL_DIR"
    fi
    printf 'clinic-wa uninstalled. Data directory %s was kept.\n' "${CLINIC_HOME:-$HOME}"
}

MODE="install"
for arg in "$@"; do
    case "$arg" in
        --check) MODE="check" ;;
        --uninstall) MODE="uninstall" ;;
        --help | -h) usage; exit 0 ;;
        *) usage_error "unknown argument: $arg" ;;
    esac
done

detect_target
BASE_URL="${CLINIC_INSTALL_BASE_URL:-https://github.com/Eduardo12Pacheco/agente-whatsapp-clinica/releases/download/v${VERSION}}"

case "$MODE" in
    check)
        check_prerequisites
        exit 0
        ;;
    uninstall)
        uninstall
        exit 0
        ;;
esac

if [ -f "$INSTALL_DIR/.clinic-wa-version" ] &&
    [ "$(cat "$INSTALL_DIR/.clinic-wa-version")" = "$VERSION" ]; then
    ensure_launcher
    printf 'clinic-wa %s ya está instalada en %s\n' "$VERSION" "$INSTALL_DIR"
    exit 0
fi

require_tool tar
require_tool awk
command -v sha256sum >/dev/null 2>&1 || command -v shasum >/dev/null 2>&1 ||
    fail "missing prerequisite: sha256sum or shasum"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

printf 'Downloading %s ...\n' "$ARCHIVE"
download "$BASE_URL/SHA256SUMS" "$tmp/SHA256SUMS"
download "$BASE_URL/$ARCHIVE" "$tmp/$ARCHIVE"

expected="$(awk -v name="$ARCHIVE" '$2 == name || $2 == "*" name { print $1; exit }' "$tmp/SHA256SUMS")"
[ -n "$expected" ] || fail "SHA256SUMS does not list $ARCHIVE"
actual="$(sha256_file "$tmp/$ARCHIVE")"
if [ "$expected" != "$actual" ]; then
    fail "checksum mismatch for $ARCHIVE (expected $expected, got $actual)"
fi

mkdir -p "$tmp/extract"
tar -xzf "$tmp/$ARCHIVE" -C "$tmp/extract"
[ -x "$tmp/extract/clinic-wa/clinic-wa" ] ||
    fail "bundle does not contain an executable clinic-wa/clinic-wa"

mkdir -p "$(dirname "$INSTALL_DIR")"
rm -rf "$INSTALL_DIR"
mv "$tmp/extract/clinic-wa" "$INSTALL_DIR"
chmod +x "$INSTALL_DIR/clinic-wa"
printf '%s\n' "$VERSION" >"$INSTALL_DIR/.clinic-wa-version"
ensure_launcher

printf 'clinic-wa %s installed in %s\n' "$VERSION" "$INSTALL_DIR"
printf 'Launcher: %s\n' "$BIN_DIR/clinic-wa"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) printf 'Add %s to PATH to run clinic-wa from any directory.\n' "$BIN_DIR" ;;
esac
