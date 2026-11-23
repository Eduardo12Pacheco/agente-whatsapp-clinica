#!/usr/bin/env bash
# Manage the shared local Ollama container used for development.
# The container and its volume are shared with other repositories: never delete them.
set -euo pipefail

CONTAINER="${OLLAMA_CONTAINER:-ollama-agentes}"
VOLUME="${OLLAMA_VOLUME:-ollama-agentes}"
IMAGE="${OLLAMA_IMAGE:-ollama/ollama}"
PORT="${OLLAMA_PORT:-11500}"
URL="http://127.0.0.1:${PORT}"
CHAT_MODEL="${CLINIC_CHAT_MODEL:-qwen2.5:7b-instruct}"
EMBED_MODEL="${CLINIC_EMBED_MODEL:-bge-m3}"

usage() {
    cat <<'EOF'
Usage: scripts/ollama-dev.sh <command>

Commands:
  up       Start (or create) the shared ollama-agentes container and wait for the API
  pull     Pull the chat and embedding models named in the project standards
  status   Print Docker, container, volume and API status (no changes)
  --check  Same as status, but never starts anything (safe for CI)

Environment overrides: OLLAMA_CONTAINER, OLLAMA_VOLUME, OLLAMA_IMAGE, OLLAMA_PORT.
EOF
}

require_docker() {
    if ! command -v docker >/dev/null 2>&1; then
        echo "error: docker is not installed or not on PATH" >&2
        exit 3
    fi
    if ! docker info >/dev/null 2>&1; then
        echo "error: the Docker daemon is not reachable" >&2
        exit 3
    fi
}

container_state() {
    local state
    state="$(docker inspect --format '{{.State.Status}}' "${CONTAINER}" 2>/dev/null || true)"
    if [[ -z "${state}" ]]; then
        echo "missing"
    else
        echo "${state}"
    fi
}

wait_for_api() {
    local attempt
    for attempt in $(seq 1 60); do
        if curl -fsS --max-time 2 "${URL}/api/version" >/dev/null 2>&1; then
            echo "Ollama API is ready at ${URL}"
            return 0
        fi
        sleep 1
    done
    echo "error: Ollama did not answer at ${URL} after 60 seconds" >&2
    return 1
}

cmd_up() {
    require_docker
    local state
    state="$(container_state)"
    case "${state}" in
        running)
            echo "Container ${CONTAINER} is already running."
            ;;
        missing)
            echo "Creating container ${CONTAINER} on port ${PORT}..."
            if ! docker run -d --gpus all -p "${PORT}:11434" -v "${VOLUME}:/root/.ollama" \
                --name "${CONTAINER}" "${IMAGE}"; then
                echo "GPU runtime unavailable; starting without --gpus all."
                docker run -d -p "${PORT}:11434" -v "${VOLUME}:/root/.ollama" \
                    --name "${CONTAINER}" "${IMAGE}"
            fi
            ;;
        *)
            echo "Starting container ${CONTAINER} (was ${state})..."
            docker start "${CONTAINER}" >/dev/null
            ;;
    esac
    wait_for_api
}

cmd_pull() {
    require_docker
    if [[ "$(container_state)" != "running" ]]; then
        echo "error: container ${CONTAINER} is not running; run: scripts/ollama-dev.sh up" >&2
        exit 3
    fi
    docker exec "${CONTAINER}" ollama pull "${CHAT_MODEL}"
    docker exec "${CONTAINER}" ollama pull "${EMBED_MODEL}"
}

cmd_status() {
    if command -v docker >/dev/null 2>&1; then
        echo "docker: $(docker --version 2>/dev/null || echo unavailable)"
    else
        echo "docker: not installed"
    fi
    echo "container ${CONTAINER}: $(container_state)"
    if command -v docker >/dev/null 2>&1 && docker volume inspect "${VOLUME}" >/dev/null 2>&1; then
        echo "volume ${VOLUME}: present"
    else
        echo "volume ${VOLUME}: missing"
    fi
    if curl -fsS --max-time 2 "${URL}/api/version" 2>/dev/null; then
        echo "api: reachable at ${URL}"
    else
        echo "api: not reachable at ${URL}"
    fi
}

command="${1:-}"
case "${command}" in
    up) cmd_up ;;
    pull) cmd_pull ;;
    status | --check) cmd_status ;;
    -h | --help | help) usage ;;
    *)
        usage >&2
        exit 2
        ;;
esac
