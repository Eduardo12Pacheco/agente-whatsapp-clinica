#!/usr/bin/env bash
# Prepare the released Docker Compose bundle (T22/T24, S79).
#
# Creates `.env` from `.env.example` with random secrets printed exactly once.
# The wheel is already shipped inside `app/`, so no Python or uv is required on
# the host. Re-runs never overwrite an existing `.env`.
set -euo pipefail

cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

if [[ -f .env ]]; then
    echo "Keeping existing .env (secrets are not printed again)."
    exit 0
fi

if [[ ! -f .env.example ]]; then
    echo "error: .env.example is missing from the bundle" >&2
    exit 2
fi

random_hex() {
    local bytes="$1"
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -hex "$bytes"
    else
        od -An -N"$bytes" -tx1 /dev/urandom | tr -d ' \n'
    fi
}

secret="$(random_hex 32)"
password="$(random_hex 18)"

umask 077
sed \
    -e "s/^CLINIC_WEBJS_SHARED_SECRET=.*/CLINIC_WEBJS_SHARED_SECRET=$secret/" \
    -e "s/^CLINIC_ADMIN_PASSWORD=.*/CLINIC_ADMIN_PASSWORD=$password/" \
    .env.example >.env
chmod 600 .env

echo "Wrote .env (mode 0600)."
echo "CLINIC_WEBJS_SHARED_SECRET=$secret"
echo "CLINIC_ADMIN_PASSWORD=$password"
echo "These secrets are printed once; store them before closing this terminal."
